"""Path B: a local multimodal model reads the page image directly.

The model runs in Ollama on this machine. One request returns both the page
transcription and the person records, constrained to a JSON schema, so the image
is encoded once per page. Cost is local compute, not an API bill: the extractor
reports `cost_basis="local compute"` and the evaluation turns latency into cost.
"""

from __future__ import annotations

import base64
import io
import json
from typing import Any

import httpx
from PIL import Image
from pydantic import ValidationError

from docintel.schema import Page, PageResult, PartialDate, PersonRecord

DEFAULT_MODEL = "qwen3.5:4b"
DEFAULT_HOST = "http://localhost:11434"

PROMPT_V1 = """\
This is a scanned page of a German-language historical print.

1. "text": transcribe the whole page exactly, line by line. Keep historical
   spelling and letterforms (for example the long s). Do not modernize or correct.
2. "persons": list every person the page gives a birth or death for. For each:
   - "name": the name as printed
   - "birth_date", "death_date": "YYYY", "YYYY-MM" or "YYYY-MM-DD"; prefix "~"
     when the page says the date is approximate (for example "um", "ca.");
     null when the page does not state it
   - "birth_place", "death_place": the place as printed, or null
   Only report what the page states. Never guess.
"""

# v2 spells out the annotation guide (docs/ANNOTATION_GUIDE.md). Its examples come
# from the guide and the development pages only, not from the 35 test pages.
PROMPT_V2 = """\
This is a scanned page of a German-language historical print.

1. "text": transcribe the whole page exactly, line by line. Keep historical
   spelling and letterforms (for example the long s). Do not modernize or correct.

2. "persons": every person for whom the page states a birth (geb., geboren, *)
   or a death (gest., gestorben, starb, †). Leave out people with neither.
   List each person once.
   - "name": copy the name exactly as the page prints it, with abbreviations.
     Articles abbreviate their own surname to its initial: for
     "Geißler: Johann Gottfried G., geb. ..." the name is "Johann Gottfried G.".
     Do not include the heading word before the colon, do not expand initials,
     do not add the surname from the heading.
   - "birth_date", "death_date": "YYYY", "YYYY-MM" or "YYYY-MM-DD", exactly as
     precise as the page. Prefix "~" only when the page itself says "um", "ca."
     or "etwa"; a stated date is never approximate. Baptism (getauft) and
     burial (begraben) are not birth or death. null when not stated.
   - "birth_place", "death_place": the settlement only, without the preposition
     and without regional additions: "zu Langenau in der Oberlausitz" is
     "Langenau". null when not stated.
   Only report what the page states. Never guess.
"""

PROMPTS = {"v1": PROMPT_V1, "v2": PROMPT_V2}
DEFAULT_PROMPT = "v2"

_DATE = {"type": ["string", "null"]}
_PLACE = {"type": ["string", "null"]}
RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "text": {"type": "string"},
        "persons": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "birth_date": _DATE,
                    "birth_place": _PLACE,
                    "death_date": _DATE,
                    "death_place": _PLACE,
                },
                "required": ["name", "birth_date", "birth_place", "death_date", "death_place"],
            },
        },
    },
    "required": ["text", "persons"],
}


def encode_image(path: Any, max_side_px: int) -> str:
    """Load a page image, shrink it so its longer side is at most `max_side_px`, return base64 PNG.

    Image tokens dominate CPU time, so the size limit is the main speed/accuracy dial.
    """
    with Image.open(path) as source:
        img = source.convert("RGB") if source.mode not in ("L", "RGB") else source.copy()
    img.thumbnail((max_side_px, max_side_px), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")


def _date(value: Any, field: str, warnings: list[str]) -> PartialDate | None:
    if value in (None, ""):
        return None
    try:
        return PartialDate.from_iso(str(value))
    except ValueError as exc:
        warnings.append(f"{field}: dropped {value!r} ({exc})")
        return None


def _place(value: Any) -> str | None:
    text = str(value).strip() if value is not None else ""
    return text or None


def parse_response(payload: dict[str, Any]) -> tuple[str, list[PersonRecord], list[str]]:
    """Turn the model's JSON into text and records; malformed fields are dropped and noted."""
    warnings: list[str] = []
    records: list[PersonRecord] = []
    for i, item in enumerate(payload.get("persons") or []):
        try:
            records.append(
                PersonRecord(
                    name=str(item.get("name") or "").strip(),
                    birth_date=_date(item.get("birth_date"), f"persons[{i}].birth_date", warnings),
                    birth_place=_place(item.get("birth_place")),
                    death_date=_date(item.get("death_date"), f"persons[{i}].death_date", warnings),
                    death_place=_place(item.get("death_place")),
                )
            )
        except (ValidationError, AttributeError) as exc:
            warnings.append(f"persons[{i}]: dropped ({type(exc).__name__})")
    return str(payload.get("text") or ""), records, warnings


class OllamaVisionExtractor:
    """Reads a page image with a vision model served by a local Ollama."""

    def __init__(
        self,
        model: str = DEFAULT_MODEL,
        host: str = DEFAULT_HOST,
        max_side_px: int = 1600,
        prompt: str = DEFAULT_PROMPT,
        timeout_s: float = 1800,
        client: httpx.Client | None = None,
    ) -> None:
        self.model = model
        self.max_side_px = max_side_px
        if prompt not in PROMPTS:
            raise ValueError(f"unknown prompt {prompt!r}; choose from {sorted(PROMPTS)}")
        self.prompt = prompt
        # v1 keeps its original name so its stored results stay attached to it.
        suffix = "" if prompt == "v1" else f":prompt-{prompt}"
        self.name = f"vlm:{model}@{max_side_px}px{suffix}"
        self._client = client or httpx.Client(base_url=host, timeout=timeout_s)

    def request_body(self, page: Page) -> dict[str, Any]:
        return {
            "model": self.model,
            "stream": False,
            "think": False,
            "format": RESPONSE_SCHEMA,
            "options": {"temperature": 0, "seed": 0},
            "messages": [
                {
                    "role": "user",
                    "content": PROMPTS[self.prompt],
                    "images": [encode_image(page.image_path, self.max_side_px)],
                }
            ],
        }

    def run(self, page: Page) -> PageResult:
        response = self._client.post("/api/chat", json=self.request_body(page))
        response.raise_for_status()
        body = response.json()
        content = body["message"]["content"]
        try:
            payload = json.loads(content)
        except json.JSONDecodeError as exc:
            raise ValueError(f"model did not return JSON: {content[:200]!r}") from exc
        text, records, warnings = parse_response(payload)
        return PageResult(
            page_id=page.page_id,
            extractor=self.name,
            text=text,
            records=records,
            latency_s=0,  # set by run_timed
            cost_basis="local compute",
            tokens_in=body.get("prompt_eval_count"),
            tokens_out=body.get("eval_count"),
            raw={"content": content, "warnings": warnings},
        )
