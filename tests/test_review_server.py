import json
import threading
import urllib.error
import urllib.request
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from docintel.data.fields_gold import FieldGold, GoldRecord, fields_path, load_field_gold
from docintel.data.fields_gold import save_field_gold as save_gold
from docintel.data.gold import image_path, text_path
from docintel.data.manifest import ArticleRef, Manifest, PageEntry, ScanSource, TextSource
from docintel.review.server import ReviewStore, make_server


def manifest() -> Manifest:
    return Manifest(
        title="t",
        volume=8,
        seed=0,
        scan=ScanSource(commons_file="f.pdf", licence="PD", licence_url="x", pdf_page_offset=0),
        text=TextSource(site="s", licence="CC BY-SA 4.0", licence_url="y"),
        pages=[
            PageEntry(id=pid, printed_page=n, pdf_page=n, articles=[ArticleRef(title="A", revid=1)])
            for n, pid in ((1, "p1"), (2, "p2"))
        ],
    )


@pytest.fixture
def base(tmp_path: Path) -> Iterator[str]:
    m = manifest()
    for entry in m.pages:
        text = text_path(tmp_path, entry)
        text.parent.mkdir(parents=True, exist_ok=True)
        text.write_text("Kopf. 1\nMuster: Karl M., geb. 1730 zu Görlitz.\n", encoding="utf-8")
    image = image_path(tmp_path, m.pages[0])
    image.parent.mkdir(parents=True)
    image.write_bytes(b"\xff\xd8fake-jpeg")
    save_gold(
        FieldGold(
            page_id="p1",
            drafted_by="rules",
            records=[GoldRecord(name="Karl M.", birth_date="1730", birth_place="Görlitz")],
            review_hints=["…a hint…"],
        ),
        fields_path(tmp_path, "p1"),
    )
    server = make_server(ReviewStore(m, tmp_path), "127.0.0.1", 0)
    thread = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def get(url: str) -> tuple[int, bytes]:
    try:
        with urllib.request.urlopen(url) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def post(url: str, body: Any) -> tuple[int, dict[str, Any]]:
    data = body if isinstance(body, bytes) else json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_index_page_and_page_list(base: str) -> None:
    status, html = get(base + "/")
    assert status == 200 and b"Field review" in html
    status, body = get(base + "/api/pages")
    pages = json.loads(body)
    assert [(p["id"], p["reviewed"], p["records"], p["hints"]) for p in pages] == [
        ("p1", False, 1, 1),
        ("p2", False, 0, 0),
    ]


def test_page_detail_and_image(base: str) -> None:
    status, body = get(base + "/api/pages/p1")
    page = json.loads(body)
    assert status == 200
    assert page["text"].startswith("Kopf. 1")
    assert page["gold"]["records"][0]["name"] == "Karl M."
    assert get(base + "/image/p1") == (200, b"\xff\xd8fake-jpeg")
    assert get(base + "/image/p2")[0] == 404  # not downloaded


@pytest.mark.parametrize("path", ["/api/pages/p9", "/api/pages/../manifest", "/image/..%2Fp1"])
def test_unknown_pages_are_refused(base: str, path: str) -> None:
    assert get(base + path)[0] == 404


def test_saving_as_reviewed_keeps_draft_metadata(base: str, tmp_path: Path) -> None:
    records = [
        {"name": "Karl M.", "birth_date": "1730", "birth_place": "Görlitz"},
        {"name": " Johann M. ", "death_date": "1760-02-07", "birth_place": ""},
    ]
    status, saved = post(
        base + "/api/pages/p1", {"records": records, "notes": "n", "reviewed": True}
    )
    assert status == 200
    assert saved["reviewed"] is True
    gold = load_field_gold(fields_path(tmp_path, "p1"))
    assert gold.reviewed and gold.reviewed_on is not None
    assert [r.name for r in gold.records] == ["Karl M.", "Johann M."]
    assert gold.records[1].birth_place is None  # empty input becomes "not stated"
    assert gold.drafted_by == "rules" and gold.review_hints == ["…a hint…"]
    assert gold.notes == "n"

    status, _ = post(base + "/api/pages/p1", {"records": records, "reviewed": False})
    gold = load_field_gold(fields_path(tmp_path, "p1"))
    assert (gold.reviewed, gold.reviewed_on) == (False, None)


@pytest.mark.parametrize(
    ("records", "message"),
    [
        ([{"name": "Karl M.", "birth_date": "12. März 1730"}], "person 1"),
        ([{"name": "Karl M."}, {"name": "X", "death_date": "1700-02-30"}], "person 2"),
        ([{"name": "", "birth_date": "1730"}], "person 1"),
        ("not a list", "records must be a list"),
    ],
)
def test_invalid_input_is_refused_and_nothing_is_written(
    base: str, tmp_path: Path, records: Any, message: str
) -> None:
    before = fields_path(tmp_path, "p1").read_text(encoding="utf-8")
    status, body = post(base + "/api/pages/p1", {"records": records, "reviewed": True})
    assert status == 400
    assert message in body["error"]
    assert fields_path(tmp_path, "p1").read_text(encoding="utf-8") == before


def test_malformed_json_is_refused(base: str) -> None:
    assert post(base + "/api/pages/p1", b"{not json")[0] == 400
    assert post(base + "/api/pages/p1", b"[1, 2]")[0] == 400


def test_saving_a_page_without_a_draft_creates_its_file(base: str, tmp_path: Path) -> None:
    status, _ = post(base + "/api/pages/p2", {"records": [], "reviewed": True})
    assert status == 200
    assert load_field_gold(fields_path(tmp_path, "p2")).reviewed
