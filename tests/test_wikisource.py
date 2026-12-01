import json
from typing import Any

import httpx
import pytest

from docintel.data.wikisource import (
    Article,
    fetch_revisions,
    fetch_volume,
    pages_with_article_start,
    parse_article,
    sample_pages,
    usable_pages,
)


def wikitext(
    title: str, start: int, end: int, prev: str = "", nxt: str = "", status: str = "fertig"
) -> str:
    body = f"Text von {title} auf S. {start}."
    for page in range(start + 1, end + 1):
        body += f" {{{{Seite|{page}}}}} Weiter auf S. {page}."
    return (
        f"{{{{ADBDaten\n|TITEL={title}\n|VORIGER={prev}\n|NÄCHSTER={nxt}\n|BAND=8\n"
        f"|ANFANGSSEITE={start}\n|ENDSEITE={end}\n|BEARBEITUNGSSTAND={status}\n}}}}\n{body}"
    )


def art(title: str, start: int, end: int, prev: str = "", nxt: str = "", **kw: Any) -> Article:
    return parse_article(f"ADB:{title}", 1, wikitext(title, start, end, prev, nxt, **kw))


def test_parse_article_reads_the_header() -> None:
    a = art("Fulda, Friedrich Karl", 192, 194, prev="Füisting, Wilhelm", nxt="Fülleborn, G.")
    assert (a.volume, a.start_page, a.end_page, a.status) == (8, 192, 194, "fertig")
    assert a.previous == "ADB:Füisting, Wilhelm"
    assert a.next == "ADB:Fülleborn, G."
    assert sorted(a.pages()) == [192, 193, 194]


def test_parse_article_without_header_fails() -> None:
    with pytest.raises(ValueError):
        parse_article("ADB:X", 1, "Nur Text.")


CHAIN = [
    art("A", 10, 11, nxt="B"),
    art("B", 11, 11, prev="A", nxt="C"),
    art("C", 11, 13, prev="B", nxt="D"),
    art("D", 14, 14, prev="C", nxt="E"),  # E is missing from the index
]


def test_usable_pages_orders_articles_and_skips_incomplete_pages() -> None:
    usable = usable_pages(CHAIN)
    assert [a.title for a in usable[11]] == ["ADB:A", "ADB:B", "ADB:C"]
    assert [a.title for a in usable[12]] == ["ADB:C"]
    assert 13 in usable  # C ends on 13 and D starts on 14
    assert 10 not in usable  # A's predecessor is unknown, so A may share page 10
    assert 14 not in usable  # D's successor E is missing
    assert pages_with_article_start(usable) == [11]  # 12 and 13 only continue C


def test_unproofread_or_unsupported_pages_are_skipped() -> None:
    raw = wikitext("Y", 21, 21, prev="X", nxt="Z").replace("Text", "Text <math>x</math>")
    articles = [
        art("X", 20, 20, nxt="Y", status="korrigiert"),
        parse_article("ADB:Y", 1, raw),
        art("Z", 22, 22, prev="Y"),
    ]
    assert usable_pages(articles) == {}


def test_sample_pages_is_seeded_and_prefix_stable() -> None:
    pages = range(1, 200)
    small = sample_pages(pages, 5, seed=0)
    assert small == sample_pages(pages, 5, seed=0)
    assert set(small) <= set(sample_pages(pages, 40, seed=0))
    assert small != sample_pages(pages, 5, seed=1)


def test_fetch_volume_follows_continuation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("docintel.data.http.time.sleep", lambda _: None)

    def page(title: str, revid: int) -> dict[str, Any]:
        content = wikitext(title, 1, 1)
        return {
            "title": f"ADB:{title}",
            "revisions": [{"revid": revid, "slots": {"main": {"content": content}}}],
        }

    calls: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        params = dict(request.url.params)
        calls.append(params)
        if "gcmcontinue" not in params:
            body = {
                "continue": {"gcmcontinue": "x", "continue": "gcmcontinue||"},
                "query": {"pages": [page("A", 1)]},
            }
        else:
            body = {"query": {"pages": [page("B", 2)]}}
        return httpx.Response(200, content=json.dumps(body))

    client = httpx.Client(transport=httpx.MockTransport(handler))
    articles = fetch_volume(client, 8)
    assert [a.title for a in articles] == ["ADB:A", "ADB:B"]
    assert calls[0]["gcmtitle"] == "Kategorie:ADB:Band 8"


def test_fetch_revisions_requests_pinned_revisions_in_batches(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("docintel.data.http.time.sleep", lambda _: None)
    calls: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        params = dict(request.url.params)
        calls.append(params)
        pages = [
            {
                "title": f"ADB:R{r}",
                "revisions": [
                    {"revid": int(r), "slots": {"main": {"content": wikitext("R", 1, 1)}}}
                ],
            }
            for r in params["revids"].split("|")
        ]
        return httpx.Response(200, content=json.dumps({"query": {"pages": pages}}))

    client = httpx.Client(transport=httpx.MockTransport(handler))
    articles = fetch_revisions(client, list(range(1, 61)))
    assert [a.revid for a in articles] == list(range(1, 61))
    assert [len(c["revids"].split("|")) for c in calls] == [50, 10]
    assert all(c["rvslots"] == "main" for c in calls)
