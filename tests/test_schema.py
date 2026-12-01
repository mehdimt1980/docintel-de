from pathlib import Path

import pytest
from pydantic import ValidationError

from docintel.extractors import Extractor, run_timed
from docintel.schema import Page, PageResult, PartialDate, PersonRecord


@pytest.mark.parametrize(
    ("date", "iso"),
    [
        (PartialDate(year=1650), "1650"),
        (PartialDate(year=1650, month=3), "1650-03"),
        (PartialDate(year=1650, month=3, day=12), "1650-03-12"),
        (PartialDate(year=987), "0987"),
    ],
)
def test_partial_date_iso(date: PartialDate, iso: str) -> None:
    assert date.iso() == iso


@pytest.mark.parametrize(
    "kwargs",
    [
        {"year": 1650, "day": 3},  # day without month
        {"year": 1650, "month": 13},
        {"year": 1650, "month": 2, "day": 30},
        {"year": 1700, "month": 2, "day": 29},  # 1700 was not a leap year (Gregorian)
    ],
)
def test_partial_date_rejects_impossible_dates(kwargs: dict[str, int]) -> None:
    with pytest.raises(ValidationError):
        PartialDate(**kwargs)


def test_person_record_needs_a_name() -> None:
    with pytest.raises(ValidationError):
        PersonRecord(name="")


PAGE = Page(page_id="p1", image_path=Path("p1.png"), source_url="https://example.org", licence="PD")


class _Good:
    name = "good"

    def run(self, page: Page) -> PageResult:
        return PageResult(
            page_id=page.page_id,
            extractor=self.name,
            text="Johann",
            records=[PersonRecord(name="Johann")],
            latency_s=0,
        )


class _Broken:
    name = "broken"

    def run(self, page: Page) -> PageResult:
        raise RuntimeError("model unavailable")


def test_extractors_satisfy_protocol() -> None:
    assert isinstance(_Good(), Extractor)
    assert isinstance(_Broken(), Extractor)


def test_run_timed_measures_latency() -> None:
    result = run_timed(_Good(), PAGE)
    assert result.ok
    assert result.latency_s > 0
    assert result.records[0].name == "Johann"


def test_run_timed_records_failure_instead_of_raising() -> None:
    result = run_timed(_Broken(), PAGE)
    assert not result.ok
    assert result.error == "RuntimeError: model unavailable"
    assert result.extractor == "broken"
    assert result.records == []
