from pathlib import Path

import pytest

from docintel.eval.report import markdown, percentile, summarize
from docintel.runs import load_runs, result_path, run_pages, slug
from docintel.schema import Page, PageResult


class Counting:
    """Fake extractor: echoes a fixed text, fails on request, counts calls."""

    def __init__(self, text: str = "abcd", fail_on: frozenset[str] = frozenset()) -> None:
        self.name = "fake:model@1px"
        self.text = text
        self.fail_on = fail_on
        self.calls = 0

    def run(self, page: Page) -> PageResult:
        self.calls += 1
        if page.page_id in self.fail_on:
            raise RuntimeError("boom")
        return PageResult(
            page_id=page.page_id,
            extractor=self.name,
            text=self.text,
            latency_s=0,
            cost_basis="local compute",
        )


def page(page_id: str, gt: str | None = "abcd") -> Page:
    return Page(page_id=page_id, image_path=Path("x.jpg"), source_url="u", licence="PD", gt_text=gt)


def test_slug_makes_a_safe_folder_name() -> None:
    assert slug("ocr:tesseract:script/Fraktur:psm3") == "ocr_tesseract_script_Fraktur_psm3"


def test_results_are_stored_and_reused(tmp_path: Path) -> None:
    extractor = Counting()
    pages = [page("p1"), page("p2")]

    first = run_pages(extractor, pages, tmp_path)
    second = run_pages(extractor, pages, tmp_path)

    assert extractor.calls == 2
    assert [ran for _, _, ran in first] == [True, True]
    assert [ran for _, _, ran in second] == [False, False]
    assert result_path(tmp_path, extractor.name, "p1").exists()

    run_pages(extractor, pages, tmp_path, force=True)
    assert extractor.calls == 4


def test_failed_pages_are_retried_but_successes_are_not(tmp_path: Path) -> None:
    run_pages(Counting(fail_on=frozenset({"p2"})), [page("p1"), page("p2")], tmp_path)
    retry = Counting()
    results = run_pages(retry, [page("p1"), page("p2")], tmp_path)
    assert retry.calls == 1
    assert [r.ok for _, r, _ in results] == [True, True]


def test_load_runs_groups_by_extractor(tmp_path: Path) -> None:
    run_pages(Counting(), [page("p1"), page("p2")], tmp_path)
    runs = load_runs(tmp_path)
    assert list(runs) == ["fake:model@1px"]
    assert [r.page_id for r in runs["fake:model@1px"]] == ["p1", "p2"]


@pytest.mark.parametrize(("q", "expected"), [(50, 2.0), (95, 4.0), (0, 1.0), (100, 4.0)])
def test_percentile_is_nearest_rank(q: float, expected: float) -> None:
    assert percentile([4.0, 1.0, 3.0, 2.0], q) == expected


def result(page_id: str, text: str, latency: float, error: str | None = None) -> PageResult:
    return PageResult(
        page_id=page_id,
        extractor="x",
        text=text,
        latency_s=latency,
        cost_basis="local compute",
        error=error,
    )


PAGES = {"p1": page("p1", "abcd"), "p2": page("p2", "abcdefgh"), "p3": page("p3", None)}


def test_summary_scores_only_successful_pages_with_ground_truth() -> None:
    results = [
        result("p1", "abcx", 10),  # 1 edit / 4
        result("p2", "abcdefgh", 20),  # 0 edits / 8
        result("p3", "zzz", 30),  # no ground truth
        result("p1", "", 40, error="boom"),
    ]
    s = summarize("x", results, PAGES, compute_usd_per_hour=0.36)
    assert (s.pages, s.failed, s.scored) == (4, 1, 2)
    assert s.cer_normalized == pytest.approx(1 / 12)
    assert s.latency_mean_s == pytest.approx(25)
    assert s.latency_p95_s == 40
    assert s.cost_per_page_usd == pytest.approx(25 / 3600 * 0.36)


def test_local_cost_is_not_invented_without_a_rate() -> None:
    s = summarize("x", [result("p1", "abcd", 10)], PAGES)
    assert s.cost_per_page_usd is None
    assert s.cost_basis == "local compute"


def test_markdown_has_summary_and_per_page_rows() -> None:
    runs = {"x": [result("p1", "abcx", 10), result("p2", "", 5, error="boom")]}
    summaries = [summarize("x", runs["x"], PAGES)]
    text = markdown(summaries, runs, PAGES, None)
    assert "| `x` | 2 | 1 | 25.0% | 25.0% |" in text
    assert "| p1 | 25.0% |" in text
    assert "| p2 | failed |" in text
    assert "| p3 | n/a |" in text
    assert "--compute-usd-per-hour" in text


def test_field_section_waits_for_reviewed_ground_truth() -> None:
    runs = {"x": [result("p1", "abcd", 1)]}
    text = markdown([summarize("x", runs["x"], PAGES)], runs, PAGES, None)
    assert "0 of 3 pages have field ground truth marked reviewed" in text


def test_field_scores_use_reviewed_pages_only() -> None:
    from docintel.schema import PartialDate, PersonRecord

    gold = [PersonRecord(name="Karl M.", birth_date=PartialDate(year=1730))]
    pages = {**PAGES, "p1": PAGES["p1"].model_copy(update={"gt_records": gold})}
    found = result("p1", "abcd", 1).model_copy(update={"records": gold})
    other = result("p2", "abcdefgh", 1).model_copy(update={"records": gold})
    s = summarize("x", [found, other], pages)
    assert s.field_pages == 1
    assert s.fields_exact is not None
    assert s.fields_exact.overall.f1 == 1.0
    text = markdown([s], {"x": [found, other]}, pages, None)
    assert "| `x` | 1 | 1.00 | 1.00 | 1.00 | 1.00 | 0 |" in text
