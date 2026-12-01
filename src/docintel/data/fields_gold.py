"""Field ground truth: `data/gold/fields/<page_id>.json`, written for people to edit.

A draft is pre-filled by the rule-based extractor from the ground-truth text and
marked `"reviewed": false`. Because the same rules are path A's field step, an
unreviewed draft would favour path A, so the evaluation only uses pages whose
file a person has checked against the scan and marked `"reviewed": true`
(docs/ANNOTATION_GUIDE.md).

Dates are written as text (`1726-06-14`, `1726-06`, `1726`, `~1760`) so they are
easy to edit by hand.
"""

from __future__ import annotations

import re
from pathlib import Path

from pydantic import BaseModel, Field

from docintel.fields.rules import extract_records, prepare
from docintel.schema import PartialDate, PersonRecord

DRAFTED_BY = "rules (docintel.fields.rules), from the ground-truth text"
_EVENT_WORDS = re.compile(
    r"geb\.|geboren|gebürtig|getauft|†|gest\.|gestorben|starb|begraben|\*\s*\d"
)


class GoldRecord(BaseModel):
    name: str = Field(min_length=1)
    birth_date: str | None = None
    birth_place: str | None = None
    death_date: str | None = None
    death_place: str | None = None

    @staticmethod
    def _iso(date: PartialDate | None) -> str | None:
        return None if date is None else ("~" if date.approximate else "") + date.iso()

    @classmethod
    def from_record(cls, record: PersonRecord) -> GoldRecord:
        return cls(
            name=record.name,
            birth_date=cls._iso(record.birth_date),
            birth_place=record.birth_place,
            death_date=cls._iso(record.death_date),
            death_place=record.death_place,
        )

    def to_record(self) -> PersonRecord:
        def date(value: str | None) -> PartialDate | None:
            return PartialDate.from_iso(value) if value else None

        return PersonRecord(
            name=self.name,
            birth_date=date(self.birth_date),
            birth_place=self.birth_place,
            death_date=date(self.death_date),
            death_place=self.death_place,
        )


class FieldGold(BaseModel):
    page_id: str
    reviewed: bool = False
    reviewed_on: str | None = Field(default=None, description="Date marked reviewed (ISO).")
    drafted_by: str | None = None
    records: list[GoldRecord] = Field(default_factory=list)
    review_hints: list[str] = Field(
        default_factory=list,
        description="Birth or death phrases on the page that the draft did not use. Check each.",
    )
    notes: str = ""

    def person_records(self) -> list[PersonRecord]:
        return [r.to_record() for r in self.records]


def fields_path(data_dir: Path, page_id: str) -> Path:
    return data_dir / "gold" / "fields" / f"{page_id}.json"


def load_field_gold(path: Path) -> FieldGold:
    return FieldGold.model_validate_json(path.read_text(encoding="utf-8"))


def save_field_gold(gold: FieldGold, path: Path) -> None:
    """Write atomically, so an interrupted save never leaves a half-written annotation file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(gold.model_dump_json(indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def draft(page_id: str, text: str) -> FieldGold:
    """A draft for a person to review: rule output plus every event phrase it did not use."""
    records = extract_records(text)
    evidence = [e for r in records for e in (r.evidence or "").split("; ") if e]
    hints = []
    for line in prepare(text):
        covered = [(m.start(), m.end()) for e in evidence for m in re.finditer(re.escape(e), line)]
        for m in _EVENT_WORDS.finditer(line):
            if any(a <= m.start() and m.end() <= b for a, b in covered):
                continue
            hints.append(f"…{line[max(0, m.start() - 60) : m.end() + 60]}…")
    return FieldGold(
        page_id=page_id,
        drafted_by=DRAFTED_BY,
        records=[GoldRecord.from_record(r) for r in records],
        review_hints=hints,
    )
