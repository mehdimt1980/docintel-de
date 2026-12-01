"""`data/manifest.yaml`: which pages are in the data set, and where each piece comes from.

The manifest is committed; images are not. Article revisions are pinned so the
ground truth can be rebuilt exactly, and each image's checksum is recorded on
first download.
"""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, Field


class ScanSource(BaseModel):
    commons_file: str
    licence: str
    licence_url: str
    image_width_px: int = 1920
    pdf_page_offset: int = Field(description="pdf_page = printed_page + offset, before checking")


class TextSource(BaseModel):
    site: str
    licence: str
    licence_url: str


class ArticleRef(BaseModel):
    title: str
    revid: int


class TextCorrection(BaseModel):
    """A fix to the Wikisource text where it differs from the printed page."""

    find: str = Field(min_length=1)
    replace: str
    note: str = Field(min_length=1, description="What the scan shows and why this is a fix.")


class PageEntry(BaseModel):
    id: str
    printed_page: int
    pdf_page: int
    running_header: str | None = Field(
        default=None,
        description="Header line as printed (page number and catchword). Wikisource omits it, "
        "so it is transcribed by hand from the scan.",
    )
    footer: str | None = Field(
        default=None,
        description="Printer's signature line at the foot of the first page of each sheet "
        "(e.g. 'Allgem. deutsche Biographie. VIII. 14'), transcribed by hand; Wikisource "
        "omits it. None on pages without one.",
    )
    image_sha256: str | None = None
    articles: list[ArticleRef]
    corrections: list[TextCorrection] = Field(default_factory=list)


class Manifest(BaseModel):
    title: str
    volume: int
    seed: int
    scan: ScanSource
    text: TextSource
    pages: list[PageEntry] = Field(default_factory=list)

    def page_id(self, printed_page: int) -> str:
        return f"adb{self.volume:02d}-{printed_page:04d}"


def load_manifest(path: Path) -> Manifest:
    return Manifest.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


def save_manifest(manifest: Manifest, path: Path) -> None:
    data = manifest.model_dump(mode="json")
    path.write_text(
        yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=100), encoding="utf-8"
    )
