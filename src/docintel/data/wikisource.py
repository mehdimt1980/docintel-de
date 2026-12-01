"""The ADB volume index on German Wikisource, and which printed pages are usable.

A page is usable as ground truth only if its full text is known: every article
on it is present, proofread ("fertig") and linked to its neighbours, and none of
its text contains markup the converter does not handle.
"""

from __future__ import annotations

import random
from collections.abc import Iterable, Iterator
from typing import Any

import httpx
import mwparserfromhell
from pydantic import BaseModel

from docintel.data.http import get
from docintel.data.wikitext import has_unsupported, split_by_page

API = "https://de.wikisource.org/w/api.php"
PROOFREAD = "fertig"


class Article(BaseModel):
    title: str
    revid: int
    volume: int
    start_page: int
    end_page: int
    previous: str | None
    next: str | None
    status: str
    wikitext: str

    def pages(self) -> dict[int, str]:
        return split_by_page(self.wikitext, self.start_page)


def parse_article(title: str, revid: int, wikitext: str) -> Article:
    """Read the `{{ADBDaten}}` header of one article."""
    for template in mwparserfromhell.parse(wikitext).filter_templates(recursive=False):
        if str(template.name).strip() == "ADBDaten":
            break
    else:
        raise ValueError(f"{title}: no ADBDaten template")

    def field(name: str) -> str:
        return str(template.get(name).value).strip() if template.has(name) else ""

    return Article(
        title=title,
        revid=revid,
        volume=int(field("BAND")),
        start_page=int(field("ANFANGSSEITE")),
        end_page=int(field("ENDSEITE")),
        previous=f"ADB:{field('VORIGER')}" if field("VORIGER") else None,
        next=f"ADB:{field('NÄCHSTER')}" if field("NÄCHSTER") else None,
        status=field("BEARBEITUNGSSTAND"),
        wikitext=wikitext,
    )


def _query(client: httpx.Client, params: dict[str, Any]) -> Iterator[dict[str, Any]]:
    """Run a MediaWiki query, following continuation."""
    base = {"action": "query", "format": "json", "formatversion": "2", **params}
    cont: dict[str, Any] = {}
    while True:
        data = get(client, API, params={**base, **cont}).json()
        yield from data.get("query", {}).get("pages", [])
        if "continue" not in data:
            return
        cont = data["continue"]


def _articles(pages: Iterable[dict[str, Any]]) -> list[Article]:
    out = []
    for page in pages:
        rev = page["revisions"][0]
        out.append(parse_article(page["title"], rev["revid"], rev["slots"]["main"]["content"]))
    return out


def fetch_volume(client: httpx.Client, volume: int) -> list[Article]:
    """All articles of one ADB volume at their current revisions."""
    return _articles(
        _query(
            client,
            {
                "generator": "categorymembers",
                "gcmtitle": f"Kategorie:ADB:Band {volume}",
                "gcmnamespace": "0",
                "gcmlimit": "50",
                "prop": "revisions",
                "rvprop": "ids|content",
                "rvslots": "main",
            },
        )
    )


def fetch_revisions(client: httpx.Client, revids: list[int]) -> list[Article]:
    """Articles at pinned revisions, so ground truth does not drift with later edits."""
    out: list[Article] = []
    for i in range(0, len(revids), 50):
        batch = "|".join(str(r) for r in revids[i : i + 50])
        out += _articles(
            _query(
                client,
                {"revids": batch, "prop": "revisions", "rvprop": "ids|content", "rvslots": "main"},
            )
        )
    return out


def usable_pages(articles: list[Article]) -> dict[int, list[Article]]:
    """Printed pages whose full text is known, each with its articles in printed order."""
    by_title = {a.title: a for a in articles}
    covering: dict[int, list[Article]] = {}
    for article in articles:
        for page in range(article.start_page, article.end_page + 1):
            covering.setdefault(page, []).append(article)

    usable: dict[int, list[Article]] = {}
    for page, found in covering.items():
        ordered = _in_printed_order(found)
        if ordered is None:
            continue
        first, last = ordered[0], ordered[-1]
        before = by_title.get(first.previous) if first.previous else None
        after = by_title.get(last.next) if last.next else None
        if first.start_page == page and (before is None or before.end_page >= page):
            continue  # an article ending on this page is missing
        if last.end_page == page and (after is None or after.start_page <= page):
            continue  # an article starting on this page is missing
        if any(a.status != PROOFREAD for a in ordered):
            continue
        if any(has_unsupported(a.pages().get(page, "")) for a in ordered):
            continue
        usable[page] = ordered
    return dict(sorted(usable.items()))


def _in_printed_order(articles: list[Article]) -> list[Article] | None:
    """Order articles on one page by their previous/next links; None if the links do not form
    one unbroken chain."""
    titles = {a.title for a in articles}
    heads = [a for a in articles if a.previous not in titles]
    if len(heads) != 1:
        return None
    by_title = {a.title: a for a in articles}
    ordered = [heads[0]]
    while ordered[-1].next in titles:
        nxt = by_title[ordered[-1].next or ""]
        if nxt.previous != ordered[-1].title or nxt in ordered:
            return None
        ordered.append(nxt)
    return ordered if len(ordered) == len(articles) else None


def pages_with_article_start(usable: dict[int, list[Article]]) -> list[int]:
    """Usable pages where at least one biography begins. ADB entries state birth and death
    in their opening lines, so these pages carry the fields the evaluation scores."""
    return [page for page, arts in usable.items() if any(a.start_page == page for a in arts)]


def sample_pages(pages: Iterable[int], count: int, seed: int) -> list[int]:
    """A seeded random sample. Prefix-stable: a larger count keeps the smaller sample."""
    order = sorted(pages)
    random.Random(seed).shuffle(order)
    return sorted(order[:count])
