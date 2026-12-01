"""Ground-truth page text, and loading pages for evaluation."""

from __future__ import annotations

from pathlib import Path

from docintel.data.fields_gold import fields_path, load_field_gold
from docintel.data.manifest import Manifest, PageEntry
from docintel.data.wikisource import Article
from docintel.schema import Page


def page_text(entry: PageEntry, articles: dict[int, Article]) -> str:
    """Running header, each article's text on this page in printed order, then the footer."""
    if entry.running_header is None:
        raise ValueError(f"{entry.id}: running header not transcribed yet")
    parts = [entry.running_header]
    for ref in entry.articles:
        article = articles[ref.revid]
        if article.title != ref.title:
            raise ValueError(
                f"{entry.id}: revision {ref.revid} is {article.title}, not {ref.title}"
            )
        parts.append(article.pages()[entry.printed_page])
    if entry.footer is not None:
        parts.append(entry.footer)
    text = "\n".join(parts) + "\n"
    for fix in entry.corrections:
        if text.count(fix.find) != 1:
            raise ValueError(f"{entry.id}: correction must match exactly once: {fix.find!r}")
        text = text.replace(fix.find, fix.replace)
    return text


def image_path(data_dir: Path, entry: PageEntry) -> Path:
    return data_dir / "raw" / f"{entry.id}.jpg"


def text_path(data_dir: Path, entry: PageEntry) -> Path:
    return data_dir / "gold" / "text" / f"{entry.id}.txt"


def load_pages(manifest: Manifest, data_dir: Path) -> list[Page]:
    """Pages for evaluation, with ground-truth text where it has been built and ground-truth
    records only where a person has reviewed them."""
    pages = []
    for entry in manifest.pages:
        gold = text_path(data_dir, entry)
        fields = fields_path(data_dir, entry.id)
        records = None
        if fields.exists():
            field_gold = load_field_gold(fields)
            records = field_gold.person_records() if field_gold.reviewed else None
        pages.append(
            Page(
                page_id=entry.id,
                image_path=image_path(data_dir, entry),
                source_url=f"https://commons.wikimedia.org/wiki/File:{manifest.scan.commons_file}"
                f"?page={entry.pdf_page}",
                licence=manifest.scan.licence,
                gt_text=gold.read_text(encoding="utf-8") if gold.exists() else None,
                gt_records=records,
            )
        )
    return pages
