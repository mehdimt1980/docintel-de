"""`docintel review`: a small local server for reviewing field ground truth.

Standard library only. It listens on 127.0.0.1 by default and serves:

    GET  /                    the review page
    GET  /api/pages           every page with its review status
    GET  /api/pages/<id>      one page: ground-truth text and field file
    GET  /image/<id>          the page scan
    POST /api/pages/<id>      save records, notes and the reviewed flag

Saves are validated with the same models the evaluation uses, so a malformed
date is rejected when it is typed, not when scores are computed. Only page ids
from the manifest are accepted, so requests cannot reach other files.
"""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from docintel.data.fields_gold import (
    FieldGold,
    GoldRecord,
    fields_path,
    load_field_gold,
    save_field_gold,
)
from docintel.data.gold import image_path, text_path
from docintel.data.manifest import Manifest, PageEntry, load_manifest

MAX_BODY_BYTES = 1_000_000


@dataclass
class ReviewStore:
    """Reads and writes the review data for the pages in one manifest."""

    manifest: Manifest
    data_dir: Path

    @classmethod
    def open(cls, manifest_path: Path, data_dir: Path) -> ReviewStore:
        return cls(load_manifest(manifest_path), data_dir)

    def entry(self, page_id: str) -> PageEntry | None:
        return next((p for p in self.manifest.pages if p.id == page_id), None)

    def field_gold(self, entry: PageEntry) -> FieldGold:
        path = fields_path(self.data_dir, entry.id)
        return load_field_gold(path) if path.exists() else FieldGold(page_id=entry.id)

    def summary(self) -> list[dict[str, Any]]:
        out = []
        for entry in self.manifest.pages:
            gold = self.field_gold(entry)
            out.append(
                {
                    "id": entry.id,
                    "printed_page": entry.printed_page,
                    "reviewed": gold.reviewed,
                    "records": len(gold.records),
                    "hints": len(gold.review_hints),
                }
            )
        return out

    def page(self, entry: PageEntry) -> dict[str, Any]:
        text = text_path(self.data_dir, entry)
        return {
            "id": entry.id,
            "printed_page": entry.printed_page,
            "text": text.read_text(encoding="utf-8") if text.exists() else "",
            "gold": self.field_gold(entry).model_dump(mode="json"),
        }

    def save(self, entry: PageEntry, body: dict[str, Any], today: dt.date) -> FieldGold:
        """Validate and save. Raises ValueError with a readable message for bad input."""
        if not isinstance(body.get("records"), list):
            raise ValueError("records must be a list")
        records: list[GoldRecord] = []
        for i, raw in enumerate(body["records"]):
            if not isinstance(raw, dict):
                raise ValueError(f"person {i + 1}: not an object")
            cleaned = {k: (v.strip() or None) if isinstance(v, str) else v for k, v in raw.items()}
            try:
                record = GoldRecord.model_validate(cleaned)
                record.to_record()  # parses the dates
            except (ValidationError, ValueError) as exc:
                raise ValueError(f"person {i + 1}: {_message(exc)}") from exc
            records.append(record)
        reviewed = bool(body.get("reviewed", False))
        current = self.field_gold(entry)
        updated = current.model_copy(
            update={
                "records": records,
                "notes": str(body.get("notes", "")),
                "reviewed": reviewed,
                "reviewed_on": today.isoformat() if reviewed else None,
            }
        )
        save_field_gold(updated, fields_path(self.data_dir, entry.id))
        return updated


def _message(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        return "; ".join(
            f"{'.'.join(str(p) for p in e['loc']) or 'record'}: {e['msg']}" for e in exc.errors()
        )
    return str(exc)


def make_handler(store: ReviewStore) -> type[BaseHTTPRequestHandler]:
    index = resources.files("docintel.review").joinpath("index.html").read_bytes()

    class Handler(BaseHTTPRequestHandler):
        server_version = "docintel-review"

        def log_message(self, format: str, *args: Any) -> None:  # quiet by default
            return

        def _send(self, status: HTTPStatus, body: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, status: HTTPStatus, payload: Any) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self._send(status, body, "application/json; charset=utf-8")

        def _entry(self, prefix: str) -> PageEntry | None:
            entry = store.entry(self.path.removeprefix(prefix).split("?")[0])
            if entry is None:
                self._json(HTTPStatus.NOT_FOUND, {"error": "unknown page"})
            return entry

        def do_GET(self) -> None:
            if self.path in ("/", "/index.html"):
                self._send(HTTPStatus.OK, index, "text/html; charset=utf-8")
            elif self.path == "/api/pages":
                self._json(HTTPStatus.OK, store.summary())
            elif self.path.startswith("/api/pages/"):
                if entry := self._entry("/api/pages/"):
                    self._json(HTTPStatus.OK, store.page(entry))
            elif self.path.startswith("/image/"):
                if entry := self._entry("/image/"):
                    path = image_path(store.data_dir, entry)
                    if not path.exists():
                        self._json(HTTPStatus.NOT_FOUND, {"error": "run `docintel data fetch`"})
                    else:
                        self._send(HTTPStatus.OK, path.read_bytes(), "image/jpeg")
            else:
                self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})

        def do_POST(self) -> None:
            if not self.path.startswith("/api/pages/"):
                self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})
                return
            entry = self._entry("/api/pages/")
            if entry is None:
                return
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY_BYTES:
                self._json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "too large"})
                return
            try:
                body = json.loads(self.rfile.read(length) or b"{}")
                if not isinstance(body, dict):
                    raise ValueError("expected a JSON object")
                saved = store.save(entry, body, dt.date.today())
            except (ValueError, json.JSONDecodeError) as exc:
                self._json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return
            self._json(HTTPStatus.OK, saved.model_dump(mode="json"))

    return Handler


def make_server(store: ReviewStore, host: str, port: int) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), make_handler(store))
