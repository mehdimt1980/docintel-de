from pathlib import Path

from docintel.data.fields_gold import (
    FieldGold,
    GoldRecord,
    draft,
    fields_path,
    load_field_gold,
    save_field_gold,
)
from docintel.data.gold import load_pages, text_path
from docintel.data.manifest import ArticleRef, Manifest, PageEntry, ScanSource, TextSource
from docintel.extractors import run_timed
from docintel.extractors.pipeline import OcrThenFields
from docintel.fields.rules import extract_records
from docintel.schema import Page, PageResult, PartialDate

TEXT = (
    "Kopf. 12\n"
    "Muster: Karl M., Kantor, Sohn des Pfarrers Johann M. (gest. am 7. Febr. 1760), "
    "geb. am 2. Jan. 1730 zu Görlitz, † um 1790 in Halle.\n"
)


def test_gold_dates_are_written_as_text_and_read_back() -> None:
    record = GoldRecord(name="Karl M.", birth_date="1730-01-02", death_date="~1790")
    person = record.to_record()
    assert person.birth_date == PartialDate(year=1730, month=1, day=2)
    assert person.death_date == PartialDate(year=1790, approximate=True)
    assert GoldRecord.from_record(person) == record


def test_draft_uses_the_rules_and_lists_unused_event_phrases() -> None:
    gold = draft("p1", TEXT)
    assert not gold.reviewed
    assert gold.drafted_by is not None
    assert [r.name for r in gold.records] == ["Karl M."]
    # The rules give the subject the father's death (the first death phrase), so the
    # subject's own "†" stays unused and is listed for the reviewer.
    assert gold.records[0].death_date == "1760-02-07"
    (hint,) = gold.review_hints  # "geb." and "gest." were used; only "†" was not
    assert "† um 1790" in hint


def manifest() -> Manifest:
    return Manifest(
        title="t",
        volume=8,
        seed=0,
        scan=ScanSource(commons_file="f.pdf", licence="PD", licence_url="x", pdf_page_offset=0),
        text=TextSource(site="s", licence="CC BY-SA 4.0", licence_url="y"),
        pages=[
            PageEntry(id=pid, printed_page=n, pdf_page=n, articles=[ArticleRef(title="A", revid=1)])
            for n, pid in ((1, "p1"), (2, "p2"), (3, "p3"))
        ],
    )


def test_only_reviewed_field_gold_reaches_the_evaluation(tmp_path: Path) -> None:
    m = manifest()
    for entry in m.pages:
        path = text_path(tmp_path, entry)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(TEXT, encoding="utf-8")
    reviewed = FieldGold(page_id="p1", reviewed=True, records=[GoldRecord(name="Karl M.")])
    save_field_gold(reviewed, fields_path(tmp_path, "p1"))
    save_field_gold(draft("p2", TEXT), fields_path(tmp_path, "p2"))

    pages = {p.page_id: p for p in load_pages(m, tmp_path)}
    assert pages["p1"].gt_records is not None
    assert [r.name for r in pages["p1"].gt_records] == ["Karl M."]
    assert pages["p2"].gt_records is None  # draft, not reviewed
    assert pages["p3"].gt_records is None  # no file
    assert load_field_gold(fields_path(tmp_path, "p1")).reviewed


class FakeOcr:
    name = "ocr:fake"

    def run(self, page: Page) -> PageResult:
        return PageResult(
            page_id=page.page_id, extractor=self.name, text=TEXT, latency_s=0, cost_basis="local"
        )


def test_ocr_then_fields_adds_records_and_names_the_combination() -> None:
    page = Page(page_id="p", image_path=Path("x"), source_url="u", licence="PD")
    result = run_timed(OcrThenFields(FakeOcr(), extract_records, "rules"), page)
    assert result.extractor == "ocr:fake+rules"
    assert result.text == TEXT
    assert [r.name for r in result.records] == ["Karl M."]
