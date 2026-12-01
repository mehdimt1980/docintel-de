"""Path A, step 1: classic OCR with Tesseract.

Calls the `tesseract` command line, so the only requirement is the installed
binary and its language data, e.g. `Fraktur` (Ubuntu's name for the Fraktur
script model), `frk` or `deu`. It returns text only; person records come from a
separate field extractor.
"""

from __future__ import annotations

import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from docintel.schema import Page, PageResult

Runner = Callable[..., subprocess.CompletedProcess[str]]


class TesseractExtractor:
    """OCR a page image with Tesseract."""

    def __init__(
        self,
        lang: str = "Fraktur",
        psm: int = 3,
        binary: str = "tesseract",
        tessdata_dir: Path | None = None,
        timeout_s: float = 600,
        runner: Runner = subprocess.run,
    ) -> None:
        self.lang = lang
        self.psm = psm
        self.binary = binary
        self.tessdata_dir = tessdata_dir
        self.timeout_s = timeout_s
        self._run = runner
        self.name = f"ocr:tesseract:{lang}:psm{psm}"

    def command(self, image: Path) -> list[str]:
        cmd = [self.binary, str(image), "stdout", "-l", self.lang, "--psm", str(self.psm)]
        if self.tessdata_dir is not None:
            cmd += ["--tessdata-dir", str(self.tessdata_dir)]
        return cmd

    def _call(self, args: Sequence[str]) -> subprocess.CompletedProcess[str]:
        return self._run(
            list(args), capture_output=True, text=True, timeout=self.timeout_s, check=False
        )

    def version(self) -> str:
        """First line of `tesseract --version`, recorded with each result."""
        return self._call([self.binary, "--version"]).stdout.splitlines()[0].strip()

    def run(self, page: Page) -> PageResult:
        if not Path(page.image_path).exists():
            raise FileNotFoundError(f"image not downloaded: {page.image_path}")
        cmd = self.command(Path(page.image_path))
        proc = self._call(cmd)
        if proc.returncode != 0:
            raise RuntimeError(f"tesseract exited {proc.returncode}: {proc.stderr.strip()[-500:]}")
        raw: dict[str, Any] = {"command": cmd, "version": self.version()}
        if proc.stderr.strip():
            raw["stderr"] = proc.stderr.strip()[-2000:]
        return PageResult(
            page_id=page.page_id,
            extractor=self.name,
            text=proc.stdout,
            latency_s=0,  # set by run_timed
            cost_basis="local compute",
            raw=raw,
        )
