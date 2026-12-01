"""Path A as one extractor: OCR text, then rule-based field extraction on it."""

from __future__ import annotations

from collections.abc import Callable

from docintel.extractors.base import Extractor
from docintel.schema import Page, PageResult, PersonRecord


class OcrThenFields:
    """Runs an OCR extractor, then a text-to-records function on its output."""

    def __init__(
        self,
        ocr: Extractor,
        fields: Callable[[str], list[PersonRecord]],
        fields_name: str,
    ) -> None:
        self.ocr = ocr
        self.fields = fields
        self.name = f"{ocr.name}+{fields_name}"

    def run(self, page: Page) -> PageResult:
        result = self.ocr.run(page)
        records = self.fields(result.text or "")
        return result.model_copy(update={"extractor": self.name, "records": records})
