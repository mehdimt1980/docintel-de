"""The one interface both extraction paths implement."""

from __future__ import annotations

import time
from typing import Protocol, runtime_checkable

from docintel.schema import Page, PageResult


@runtime_checkable
class Extractor(Protocol):
    """Turns a page image into text and/or person records.

    Implementations fill in `text`, `records`, cost and token fields. Latency is
    measured by `run_timed`, so every extractor is timed the same way.
    """

    name: str

    def run(self, page: Page) -> PageResult: ...


def run_timed(extractor: Extractor, page: Page) -> PageResult:
    """Run an extractor on one page, timing it and recording failure instead of raising.

    One bad page must not stop an evaluation run; the error is kept on the result
    and counted in the report.
    """
    start = time.perf_counter()
    try:
        result = extractor.run(page)
    except Exception as exc:  # any failure becomes a recorded result
        return PageResult(
            page_id=page.page_id,
            extractor=extractor.name,
            latency_s=time.perf_counter() - start,
            error=f"{type(exc).__name__}: {exc}",
        )
    return result.model_copy(update={"latency_s": time.perf_counter() - start})
