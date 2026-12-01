"""Command-line entry point: `docintel <command>`.

docintel data select --count 5   add sampled pages to data/manifest.yaml
docintel data fetch              download page images into data/raw/
docintel data gold               build ground-truth text into data/gold/text/
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from docintel import __version__
from docintel.data import commons, gold
from docintel.data.http import make_client
from docintel.data.manifest import ArticleRef, PageEntry, load_manifest, save_manifest
from docintel.data.wikisource import (
    fetch_revisions,
    fetch_volume,
    pages_with_article_start,
    sample_pages,
    usable_pages,
)


def _data_select(args: argparse.Namespace) -> int:
    manifest = load_manifest(args.manifest)
    with make_client() as client:
        articles = fetch_volume(client, manifest.volume)
    usable = usable_pages(articles)
    candidates = pages_with_article_start(usable)
    chosen = sample_pages(candidates, args.count, seed=manifest.seed)
    known = {p.printed_page for p in manifest.pages}
    added = [p for p in chosen if p not in known]
    for printed in added:
        manifest.pages.append(
            PageEntry(
                id=manifest.page_id(printed),
                printed_page=printed,
                pdf_page=printed + manifest.scan.pdf_page_offset,
                articles=[ArticleRef(title=a.title, revid=a.revid) for a in usable[printed]],
            )
        )
    manifest.pages.sort(key=lambda p: p.printed_page)
    save_manifest(manifest, args.manifest)
    print(
        f"{len(articles)} articles, {len(usable)} usable pages, {len(candidates)} with an "
        f"article start; added {len(added)}: {added}"
    )
    print("Next: check each new page's pdf_page and transcribe its running_header.")
    return 0


def _data_fetch(args: argparse.Namespace) -> int:
    manifest = load_manifest(args.manifest)
    scan = manifest.scan
    with make_client() as client:
        for entry in manifest.pages:
            dest = gold.image_path(args.data_dir, entry)
            if dest.exists() and entry.image_sha256 == commons.sha256(dest):
                continue
            url = commons.page_image_url(scan.commons_file, entry.pdf_page, scan.image_width_px)
            digest = commons.download(client, url, dest)
            if entry.image_sha256 is None:
                entry.image_sha256 = digest
            elif entry.image_sha256 != digest:
                print(
                    f"warning: {entry.id}: image differs from the recorded checksum; Commons may "
                    "have re-rendered it, so results may not match earlier runs"
                )
            print(f"{entry.id}: {dest}")
    save_manifest(manifest, args.manifest)
    return 0


def _data_gold(args: argparse.Namespace) -> int:
    manifest = load_manifest(args.manifest)
    ready = [p for p in manifest.pages if p.running_header is not None]
    waiting = [p.id for p in manifest.pages if p.running_header is None]
    revids = sorted({ref.revid for p in ready for ref in p.articles})
    with make_client() as client:
        articles = {a.revid: a for a in fetch_revisions(client, revids)}
    for entry in ready:
        out = gold.text_path(args.data_dir, entry)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(gold.page_text(entry, articles), encoding="utf-8")
        print(f"{entry.id}: {out}")
    if waiting:
        print(f"skipped (running header not transcribed yet): {', '.join(waiting)}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="docintel",
        description="Scanned German historical pages to structured records, with evaluation.",
    )
    parser.add_argument("--version", action="version", version=f"docintel {__version__}")
    commands = parser.add_subparsers(dest="command")

    data = commands.add_parser("data", help="build the data set")
    data.add_argument("--manifest", type=Path, default=Path("data/manifest.yaml"))
    data.add_argument("--data-dir", type=Path, default=Path("data"))
    data_commands = data.add_subparsers(dest="data_command", required=True)
    select = data_commands.add_parser("select", help="add sampled pages to the manifest")
    select.add_argument("--count", type=int, required=True, help="total pages wanted")
    select.set_defaults(func=_data_select)
    data_commands.add_parser("fetch", help="download page images").set_defaults(func=_data_fetch)
    data_commands.add_parser("gold", help="build ground-truth text").set_defaults(func=_data_gold)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not hasattr(args, "func"):
        parser.print_help()
        return 0
    result: int = args.func(args)
    return result


if __name__ == "__main__":
    raise SystemExit(main())
