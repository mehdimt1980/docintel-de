"""The results table: text quality, latency and cost per extractor, in Markdown."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from docintel.eval.cer import Level, corpus_cer, edit_counts
from docintel.eval.fields import FIELDS, FUZZY_THRESHOLD, FieldScores, score_pages
from docintel.schema import Page, PageResult


def percentile(values: Sequence[float], q: float) -> float:
    """Nearest-rank percentile (q in 0..100); no interpolation, so it is an observed value."""
    if not values:
        raise ValueError("no values")
    ordered = sorted(values)
    rank = max(1, math.ceil(q / 100 * len(ordered)))
    return ordered[rank - 1]


@dataclass(frozen=True)
class Summary:
    extractor: str
    pages: int
    failed: int
    scored: int
    cer_raw: float | None
    cer_normalized: float | None
    latency_mean_s: float
    latency_p50_s: float
    latency_p95_s: float
    cost_per_page_usd: float | None
    cost_basis: str
    field_pages: int = 0
    fields_exact: FieldScores | None = None
    fields_fuzzy: FieldScores | None = None


def summarize(
    extractor: str,
    results: list[PageResult],
    pages: dict[str, Page],
    compute_usd_per_hour: float | None = None,
) -> Summary:
    ok = [r for r in results if r.ok]
    pairs = [
        (pages[r.page_id].gt_text or "", r.text or "")
        for r in ok
        if r.page_id in pages and pages[r.page_id].gt_text
    ]

    def cer_at(level: Level) -> float | None:
        return corpus_cer(pairs, level) if pairs else None

    latencies = [r.latency_s for r in results]
    bases = {r.cost_basis or "unknown" for r in results}
    basis = bases.pop() if len(bases) == 1 else "mixed"
    api_costs = [r.cost_usd for r in results if r.cost_usd is not None]
    if api_costs and len(api_costs) == len(results):
        cost: float | None = sum(api_costs) / len(results)
    elif basis == "local compute" and compute_usd_per_hour is not None:
        cost = sum(latencies) / len(results) / 3600 * compute_usd_per_hour
    else:
        cost = None
    field_pairs = [
        (r.records, pages[r.page_id].gt_records or [])
        for r in ok
        if r.page_id in pages and pages[r.page_id].gt_records is not None
    ]
    return Summary(
        extractor=extractor,
        pages=len(results),
        failed=len(results) - len(ok),
        scored=len(pairs),
        cer_raw=cer_at("raw"),
        cer_normalized=cer_at("normalized"),
        latency_mean_s=sum(latencies) / len(latencies),
        latency_p50_s=percentile(latencies, 50),
        latency_p95_s=percentile(latencies, 95),
        cost_per_page_usd=cost,
        cost_basis=basis,
        field_pages=len(field_pairs),
        fields_exact=score_pages(field_pairs) if field_pairs else None,
        fields_fuzzy=score_pages(field_pairs, fuzzy=FUZZY_THRESHOLD) if field_pairs else None,
    )


def _pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.1%}"


def _cost(summary: Summary) -> str:
    if summary.cost_per_page_usd is None:
        return f"n/a ({summary.cost_basis})"
    return f"${summary.cost_per_page_usd:.4f}"


def _num(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.2f}"


def _field_section(summaries: list[Summary], pages: dict[str, Page]) -> list[str]:
    reviewed = sum(p.gt_records is not None for p in pages.values())
    lines = ["", "## Fields: persons, births, deaths", ""]
    if not reviewed:
        return [
            *lines,
            f"No field scores yet: 0 of {len(pages)} pages have field ground truth marked "
            "reviewed (`data/gold/fields/`, see docs/ANNOTATION_GUIDE.md).",
        ]
    lines += [
        f"Scored on the {reviewed} of {len(pages)} pages whose field ground truth has been "
        "reviewed. Micro-averaged over all fields. *Fuzzy* accepts names and places with "
        f"similarity of at least {FUZZY_THRESHOLD:.0%}; dates are always exact. Records with "
        "no birth or death are not records under the annotation guide and are dropped.",
        "",
        "| Extractor | Pages | Precision | Recall | F1 | F1 fuzzy | Dropped (no event) |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    with_fields = [s for s in sorted(summaries, key=lambda s: s.extractor) if s.fields_exact]
    for s in with_fields:
        assert s.fields_exact is not None and s.fields_fuzzy is not None
        o, f = s.fields_exact.overall, s.fields_fuzzy.overall
        lines.append(
            f"| `{s.extractor}` | {s.field_pages} | {_num(o.precision)} | {_num(o.recall)} | "
            f"{_num(o.f1)} | {_num(f.f1)} | {s.fields_exact.dropped_without_event} |"
        )
    lines += ["", "F1 per field (exact):", "", "| Extractor | " + " | ".join(FIELDS) + " |"]
    lines.append("|---|" + "---:|" * len(FIELDS))
    for s in with_fields:
        assert s.fields_exact is not None
        cells = [_num(s.fields_exact.by_field[f].f1) for f in FIELDS]
        lines.append(f"| `{s.extractor}` | " + " | ".join(cells) + " |")
    return lines


def markdown(
    summaries: list[Summary],
    runs: dict[str, list[PageResult]],
    pages: dict[str, Page],
    compute_usd_per_hour: float | None,
) -> str:
    lines = [
        "# Results",
        "",
        "Generated by `uv run docintel eval`. Do not edit by hand.",
        "",
        "CER is corpus-level: total edits over total ground-truth characters. "
        "*Normalized* maps long s and other historical letterforms to modern ones and joins "
        "words hyphenated across lines; it matches the ground-truth conventions "
        "(see DATA.md) and is the primary figure.",
        "",
        "| Extractor | Pages | Failed | CER raw | CER normalized | Latency mean | p50 | p95 "
        "| Cost/page |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for s in sorted(summaries, key=lambda s: s.extractor):
        lines.append(
            f"| `{s.extractor}` | {s.pages} | {s.failed} | {_pct(s.cer_raw)} | "
            f"{_pct(s.cer_normalized)} | {s.latency_mean_s:.1f} s | {s.latency_p50_s:.1f} s | "
            f"{s.latency_p95_s:.1f} s | {_cost(s)} |"
        )
    lines.append("")
    if compute_usd_per_hour is None:
        lines.append(
            "Local runs have no API bill; their cost is compute time, shown above as latency. "
            "Pass `--compute-usd-per-hour` to price it."
        )
    else:
        lines.append(f"Local compute is priced at ${compute_usd_per_hour:.2f} per hour.")

    lines += _field_section(summaries, pages)
    lines += ["", "## Per page (CER normalized)", ""]
    names = sorted(runs)
    lines.append("| Page | " + " | ".join(f"`{n}`" for n in names) + " |")
    lines.append("|---|" + "---:|" * len(names))
    for page_id in sorted(pages):
        cells = []
        for name in names:
            found = next((r for r in runs[name] if r.page_id == page_id), None)
            gt = pages[page_id].gt_text
            if found is None or not gt:
                cells.append("n/a")
            elif not found.ok:
                cells.append("failed")
            else:
                distance, length = edit_counts(gt, found.text or "", "normalized")
                cells.append(f"{distance / length:.1%}")
        lines.append(f"| {page_id} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"
