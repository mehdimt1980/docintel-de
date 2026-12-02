"""Command-line entry point: `docintel <command>`.

docintel data select --count 5   add sampled pages to data/manifest.yaml
docintel data fetch              download page images into data/raw/
docintel data gold               build ground-truth text into data/gold/text/
docintel data draft-fields       pre-fill field ground truth for review
docintel run tesseract|vlm|claude run an extractor; results into results/runs/
docintel eval                    score stored results into results/results.md
docintel review                  review field ground truth in the browser
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from docintel import __version__
from docintel.data import commons, gold
from docintel.data.fields_gold import draft, fields_path, load_field_gold, save_field_gold
from docintel.data.gold import load_pages
from docintel.data.http import make_client
from docintel.data.manifest import ArticleRef, PageEntry, load_manifest, save_manifest
from docintel.data.wikisource import (
    fetch_revisions,
    fetch_volume,
    pages_with_article_start,
    sample_pages,
    usable_pages,
)
from docintel.eval.report import markdown, summarize
from docintel.extractors.base import Extractor
from docintel.extractors.claude import DEFAULT_MODEL as CLAUDE_DEFAULT_MODEL
from docintel.extractors.claude import PRICES_USD_PER_MTOK, ClaudeVisionExtractor
from docintel.extractors.multimodal import (
    DEFAULT_MODEL,
    DEFAULT_PROMPT,
    PROMPTS,
    OllamaVisionExtractor,
)
from docintel.extractors.pipeline import OcrThenFields
from docintel.extractors.tesseract import TesseractExtractor
from docintel.fields.rules import extract_records
from docintel.review.server import ReviewStore, make_server
from docintel.runs import load_runs, run_pages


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


def _data_draft_fields(args: argparse.Namespace) -> int:
    manifest = load_manifest(args.manifest)
    for entry in manifest.pages:
        text_file = gold.text_path(args.data_dir, entry)
        out = fields_path(args.data_dir, entry.id)
        if out.exists():
            state = "reviewed" if load_field_gold(out).reviewed else "draft, not reviewed"
            print(f"{entry.id}: kept existing file ({state})")
            continue
        if not text_file.exists():
            print(f"{entry.id}: no ground-truth text yet; run `docintel data gold`")
            continue
        drafted = draft(entry.id, text_file.read_text(encoding="utf-8"))
        save_field_gold(drafted, out)
        print(
            f"{entry.id}: drafted {len(drafted.records)} records, "
            f"{len(drafted.review_hints)} hints to check -> {out}"
        )
    return 0


def _make_extractor(args: argparse.Namespace) -> Extractor:
    if args.extractor == "tesseract":
        ocr = TesseractExtractor(lang=args.lang, psm=args.psm)
        return OcrThenFields(ocr, extract_records, "rules") if args.fields == "rules" else ocr
    if args.extractor == "claude":
        return ClaudeVisionExtractor(
            model=args.model, prompt=args.prompt, max_side_px=args.max_side, effort=args.effort
        )
    return OllamaVisionExtractor(model=args.model, max_side_px=args.max_side, prompt=args.prompt)


def _run(args: argparse.Namespace) -> int:
    pages = load_pages(load_manifest(args.manifest), args.data_dir)
    if args.pages:
        pages = [p for p in pages if p.page_id in set(args.pages)]
    extractor = _make_extractor(args)
    failed = 0
    for page, result, was_run in run_pages(extractor, pages, args.runs_dir, force=args.force):
        state = "ran" if was_run else "cached"
        detail = f"error: {result.error}" if result.error else f"{result.latency_s:.1f} s"
        failed += not result.ok
        print(f"{page.page_id}: {state}, {detail}")
    return 1 if failed else 0


def _eval(args: argparse.Namespace) -> int:
    pages = {p.page_id: p for p in load_pages(load_manifest(args.manifest), args.data_dir)}
    runs = load_runs(args.runs_dir)
    if not runs:
        print(f"no results in {args.runs_dir}; run `docintel run ...` first")
        return 1
    summaries = [
        summarize(name, results, pages, args.compute_usd_per_hour) for name, results in runs.items()
    ]
    text = markdown(summaries, runs, pages, args.compute_usd_per_hour)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(text, encoding="utf-8")
    print(text)
    return 0


def _review(args: argparse.Namespace) -> int:
    store = ReviewStore.open(args.manifest, args.data_dir)
    server = make_server(store, args.host, args.port)
    print(f"Field review on http://{args.host}:{server.server_address[1]}/  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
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
    data_commands.add_parser(
        "draft-fields", help="pre-fill field ground truth for review (never overwrites)"
    ).set_defaults(func=_data_draft_fields)

    run = commands.add_parser("run", help="run an extractor over the data set")
    run.add_argument("--manifest", type=Path, default=Path("data/manifest.yaml"))
    run.add_argument("--data-dir", type=Path, default=Path("data"))
    run.add_argument("--runs-dir", type=Path, default=Path("results/runs"))
    run.add_argument("--force", action="store_true", help="re-run pages that have results")
    run.add_argument("--pages", nargs="*", help="only these page ids (end the list with --)")
    run_commands = run.add_subparsers(dest="extractor", required=True)
    tess = run_commands.add_parser("tesseract", help="classic OCR (path A, text only)")
    tess.add_argument("--lang", default="Fraktur")
    tess.add_argument("--psm", type=int, default=3)
    tess.add_argument(
        "--fields", choices=["rules", "none"], default="rules", help="field step after OCR"
    )
    tess.set_defaults(func=_run)
    vlm = run_commands.add_parser("vlm", help="local vision model in Ollama (path B)")
    vlm.add_argument("--model", default=DEFAULT_MODEL)
    vlm.add_argument("--max-side", type=int, default=1600)
    vlm.add_argument(
        "--prompt",
        choices=sorted(PROMPTS),
        default=DEFAULT_PROMPT,
        help="v1: the first run; v2: names, dates and places as the annotation guide",
    )
    vlm.set_defaults(func=_run)
    claude = run_commands.add_parser(
        "claude", help="Claude vision model over the Anthropic API (paid; needs ANTHROPIC_API_KEY)"
    )
    claude.add_argument(
        "--model", default=CLAUDE_DEFAULT_MODEL, choices=sorted(PRICES_USD_PER_MTOK)
    )
    claude.add_argument("--max-side", type=int, default=1920)
    claude.add_argument("--prompt", choices=sorted(PROMPTS), default=DEFAULT_PROMPT)
    claude.add_argument(
        "--effort", choices=["low", "medium", "high", "xhigh", "max"], default="low"
    )
    claude.set_defaults(func=_run)

    rev = commands.add_parser("review", help="review field ground truth in the browser")
    rev.add_argument("--manifest", type=Path, default=Path("data/manifest.yaml"))
    rev.add_argument("--data-dir", type=Path, default=Path("data"))
    rev.add_argument("--host", default="127.0.0.1")
    rev.add_argument("--port", type=int, default=8765)
    rev.set_defaults(func=_review)

    ev = commands.add_parser("eval", help="score stored results into results/results.md")
    ev.add_argument("--manifest", type=Path, default=Path("data/manifest.yaml"))
    ev.add_argument("--data-dir", type=Path, default=Path("data"))
    ev.add_argument("--runs-dir", type=Path, default=Path("results/runs"))
    ev.add_argument("--out", type=Path, default=Path("results/results.md"))
    ev.add_argument("--compute-usd-per-hour", type=float, default=None)
    ev.set_defaults(func=_eval)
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
