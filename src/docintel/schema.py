"""Data model shared by every extractor and by the evaluation.

Historical sources often give only a year, or a year with "um" (circa), so dates
are stored as partial dates rather than `datetime.date`.
"""

from __future__ import annotations

import calendar
from pathlib import Path
from typing import Any, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


class PartialDate(BaseModel):
    """A date known to year, month or day precision, optionally approximate."""

    model_config = ConfigDict(frozen=True)

    year: int = Field(ge=1, le=2100)
    month: int | None = Field(default=None, ge=1, le=12)
    day: int | None = Field(default=None, ge=1, le=31)
    approximate: bool = False

    @model_validator(mode="after")
    def _check_consistency(self) -> Self:
        if self.day is not None and self.month is None:
            raise ValueError("a day needs a month")
        if self.day is not None and self.month is not None:
            last = calendar.monthrange(self.year, self.month)[1]
            if self.day > last:
                raise ValueError(f"{self.year}-{self.month:02d} has no day {self.day}")
        return self

    @classmethod
    def from_iso(cls, value: str) -> PartialDate:
        """Parse `1650`, `1650-03` or `1650-03-12`; a leading `~` marks it approximate."""
        text = value.strip()
        approximate = text.startswith("~")
        parts = text.removeprefix("~").strip().split("-")
        if not 1 <= len(parts) <= 3 or not all(p.isdigit() for p in parts):
            raise ValueError(f"not a partial ISO date: {value!r}")
        year, *rest = (int(p) for p in parts)
        month = rest[0] if rest else None
        day = rest[1] if len(rest) > 1 else None
        return cls(year=year, month=month, day=day, approximate=approximate)

    def iso(self) -> str:
        """ISO 8601 at the known precision: `1650`, `1650-03` or `1650-03-12`."""
        out = f"{self.year:04d}"
        if self.month is not None:
            out += f"-{self.month:02d}"
        if self.day is not None:
            out += f"-{self.day:02d}"
        return out


class PersonRecord(BaseModel):
    """One person and the life events a page states about them."""

    name: str = Field(min_length=1)
    birth_date: PartialDate | None = None
    birth_place: str | None = None
    death_date: PartialDate | None = None
    death_place: str | None = None
    evidence: str | None = Field(
        default=None, description="Text span the record was read from, for failure analysis."
    )


class Page(BaseModel):
    """A page image plus, when available, its ground truth."""

    page_id: str = Field(min_length=1)
    image_path: Path
    source_url: str
    licence: str
    gt_text: str | None = None
    gt_records: list[PersonRecord] | None = None


class PageResult(BaseModel):
    """What one extractor produced for one page, with its cost and latency."""

    page_id: str
    extractor: str
    text: str | None = Field(
        default=None, description="Full-page transcription, if the extractor produces one."
    )
    records: list[PersonRecord] = Field(default_factory=list)
    latency_s: float = Field(ge=0)
    cost_usd: float | None = Field(default=None, ge=0)
    cost_basis: str | None = Field(
        default=None, description='How cost was computed, e.g. "api tokens" or "local compute".'
    )
    tokens_in: int | None = Field(default=None, ge=0)
    tokens_out: int | None = Field(default=None, ge=0)
    error: str | None = None
    raw: dict[str, Any] = Field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.error is None
