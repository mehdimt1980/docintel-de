"""Running extractors over the data set and storing their results.

Each result is one JSON file, `results/runs/<extractor>/<page_id>.json`. Stored
results double as a cache: a page that already has a result is not run again
unless forced, so slow or costly model runs happen once and the evaluation can
be re-run from the committed results.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from pathlib import Path

from docintel.extractors.base import Extractor, run_timed
from docintel.schema import Page, PageResult


def slug(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("_")


def result_path(runs_dir: Path, extractor_name: str, page_id: str) -> Path:
    return runs_dir / slug(extractor_name) / f"{page_id}.json"


def run_pages(
    extractor: Extractor,
    pages: Iterable[Page],
    runs_dir: Path,
    force: bool = False,
    retry_errors: bool = True,
) -> list[tuple[Page, PageResult, bool]]:
    """Run on each page, saving results. Returns (page, result, was_run) per page."""
    out = []
    for page in pages:
        path = result_path(runs_dir, extractor.name, page.page_id)
        if path.exists() and not force:
            stored = PageResult.model_validate_json(path.read_text(encoding="utf-8"))
            if stored.ok or not retry_errors:
                out.append((page, stored, False))
                continue
        result = run_timed(extractor, page)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(result.model_dump_json(indent=2) + "\n", encoding="utf-8")
        out.append((page, result, True))
    return out


def load_runs(runs_dir: Path) -> dict[str, list[PageResult]]:
    """All stored results, grouped by extractor name."""
    runs: dict[str, list[PageResult]] = {}
    for path in sorted(runs_dir.glob("*/*.json")):
        result = PageResult.model_validate_json(path.read_text(encoding="utf-8"))
        runs.setdefault(result.extractor, []).append(result)
    return runs
