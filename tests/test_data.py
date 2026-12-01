from pathlib import Path

import pytest

from docintel.data.commons import page_image_url
from docintel.data.gold import load_pages, page_text, text_path
from docintel.data.manifest import (
    ArticleRef,
    Manifest,
    PageEntry,
    ScanSource,
    TextCorrection,
    TextSource,
    load_manifest,
    save_manifest,
)
from docintel.data.wikisource import Article, parse_article

FILE = "Allgemeine deutsche biographie ... Auf veranlassung .. (IA allgemeinedeutsc08lili).pdf"


def test_page_image_url_follows_commons_thumbnail_scheme() -> None:
    url = page_image_url(FILE, 200, 1920)
    name = (
        "Allgemeine_deutsche_biographie_..._Auf_veranlassung_.._%28IA_allgemeinedeutsc08lili%29.pdf"
    )
    assert url == (
        f"https://thumb.wikimedia.org/wikipedia/commons/thumb/b/b3/{name}/page200-1920px-{name}.jpg"
    )
    assert page_image_url(f"File:{FILE}", 200, 1920) == url


def manifest(*pages: PageEntry) -> Manifest:
    return Manifest(
        title="ADB 8",
        volume=8,
        seed=0,
        scan=ScanSource(commons_file=FILE, licence="PD", licence_url="x", pdf_page_offset=8),
        text=TextSource(site="https://de.wikisource.org", licence="CC BY-SA 4.0", licence_url="y"),
        pages=list(pages),
    )


ENTRY = PageEntry(
    id="adb08-0192",
    printed_page=192,
    pdf_page=200,
    running_header="192 Fulda.",
    articles=[ArticleRef(title="ADB:A", revid=1), ArticleRef(title="ADB:B", revid=2)],
)


def test_manifest_round_trips_through_yaml(tmp_path: Path) -> None:
    path = tmp_path / "manifest.yaml"
    original = manifest(ENTRY)
    save_manifest(original, path)
    assert load_manifest(path) == original
    assert manifest().page_id(7) == "adb08-0007"


def _articles() -> dict[int, Article]:
    a = parse_article(
        "ADB:A",
        1,
        "{{ADBDaten\n|BAND=8\n|ANFANGSSEITE=191\n|ENDSEITE=192\n}}\nEnde {{Seite|192}} von A.",
    )
    b = parse_article(
        "ADB:B", 2, "{{ADBDaten\n|BAND=8\n|ANFANGSSEITE=192\n|ENDSEITE=192\n}}\n'''B:''' geb. 1724."
    )
    return {1: a, 2: b}


def test_page_text_joins_header_and_articles_in_order() -> None:
    assert page_text(ENTRY, _articles()) == "192 Fulda.\nvon A.\nB: geb. 1724.\n"


def test_page_text_needs_the_running_header() -> None:
    with pytest.raises(ValueError, match="running header"):
        page_text(ENTRY.model_copy(update={"running_header": None}), _articles())


def test_page_text_rejects_a_mismatched_revision() -> None:
    swapped = ENTRY.model_copy(update={"articles": [ArticleRef(title="ADB:A", revid=2)]})
    with pytest.raises(ValueError, match="revision 2"):
        page_text(swapped, _articles())


def test_load_pages_attaches_gold_text_when_built(tmp_path: Path) -> None:
    other = ENTRY.model_copy(update={"id": "adb08-0300", "printed_page": 300})
    m = manifest(ENTRY, other)
    gold = text_path(tmp_path, ENTRY)
    gold.parent.mkdir(parents=True)
    gold.write_text("192 Fulda.\n", encoding="utf-8")

    pages = load_pages(m, tmp_path)
    assert [p.page_id for p in pages] == ["adb08-0192", "adb08-0300"]
    assert pages[0].gt_text == "192 Fulda.\n"
    assert pages[1].gt_text is None
    assert pages[0].image_path == tmp_path / "raw" / "adb08-0192.jpg"
    assert pages[0].source_url.endswith("?page=200")


def test_corrections_fix_the_source_text_exactly_once() -> None:
    fix = TextCorrection(find="1724", replace="1725", note="scan shows 1725")
    fixed = ENTRY.model_copy(update={"corrections": [fix]})
    assert page_text(fixed, _articles()).endswith("B: geb. 1725.\n")

    ambiguous = TextCorrection(find=".", replace="!", note="matches several times")
    with pytest.raises(ValueError, match="exactly once"):
        page_text(ENTRY.model_copy(update={"corrections": [ambiguous]}), _articles())


def test_footer_comes_last() -> None:
    signed = ENTRY.model_copy(update={"footer": "Allgem. deutsche Biographie. VIII. 14"})
    assert page_text(signed, _articles()).endswith(
        "B: geb. 1724.\nAllgem. deutsche Biographie. VIII. 14\n"
    )
