"""Page images from a PDF scan on Wikimedia Commons.

Commons renders single PDF pages as JPEG thumbnails at standard widths (1920 px
is the largest that works for these files), so only the pages in the data set
are downloaded, not the whole 60 MB volume.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from urllib.parse import quote

import httpx

from docintel.data.http import get

THUMB_HOST = "https://thumb.wikimedia.org/wikipedia/commons/thumb"


def page_image_url(commons_file: str, pdf_page: int, width_px: int) -> str:
    """Thumbnail URL for one page of a PDF on Commons (1-based page number)."""
    name = commons_file.removeprefix("File:").replace(" ", "_")
    digest = hashlib.md5(name.encode("utf-8")).hexdigest()  # Commons path scheme, not security
    quoted = quote(name)
    return (
        f"{THUMB_HOST}/{digest[0]}/{digest[:2]}/{quoted}/page{pdf_page}-{width_px}px-{quoted}.jpg"
    )


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def download(client: httpx.Client, url: str, dest: Path) -> str:
    """Download to `dest` (atomically) and return the file's SHA-256."""
    response = get(client, url)
    if not response.headers.get("content-type", "").startswith("image/"):
        raise ValueError(f"not an image: {url} ({response.headers.get('content-type')})")
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    tmp.write_bytes(response.content)
    tmp.replace(dest)
    return sha256(dest)
