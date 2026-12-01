import subprocess
from pathlib import Path
from typing import Any

import pytest

from docintel.extractors import Extractor, run_timed
from docintel.extractors.tesseract import TesseractExtractor
from docintel.schema import Page


class FakeTesseract:
    """Stands in for subprocess.run; records calls and answers like the tesseract CLI."""

    def __init__(self, stdout: str = "Furrer. 209\n", returncode: int = 0) -> None:
        self.stdout = stdout
        self.returncode = returncode
        self.calls: list[list[str]] = []

    def __call__(self, args: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        self.calls.append(args)
        assert kwargs["capture_output"] and kwargs["text"] and kwargs["check"] is False
        if args[1] == "--version":
            return subprocess.CompletedProcess(args, 0, "tesseract 5.5.0\n leptonica-1.84\n", "")
        return subprocess.CompletedProcess(args, self.returncode, self.stdout, "Warning: x\n")


@pytest.fixture
def page(tmp_path: Path) -> Page:
    image = tmp_path / "p.jpg"
    image.write_bytes(b"not really a jpeg")
    return Page(page_id="p1", image_path=image, source_url="https://example.org", licence="PD")


def test_runs_tesseract_with_language_and_layout_mode(page: Page) -> None:
    fake = FakeTesseract()
    extractor = TesseractExtractor(lang="frk", psm=4, runner=fake)
    assert isinstance(extractor, Extractor)

    result = run_timed(extractor, page)

    assert result.ok
    assert result.text == "Furrer. 209\n"
    assert result.records == []
    assert result.extractor == "ocr:tesseract:frk:psm4"
    assert result.cost_basis == "local compute"
    assert fake.calls[0] == ["tesseract", str(page.image_path), "stdout", "-l", "frk", "--psm", "4"]
    assert result.raw["version"] == "tesseract 5.5.0"
    assert result.raw["stderr"] == "Warning: x"


def test_tessdata_dir_is_passed_through(page: Page) -> None:
    extractor = TesseractExtractor(tessdata_dir=Path("/models"), runner=FakeTesseract())
    assert extractor.command(page.image_path)[-2:] == ["--tessdata-dir", "/models"]


def test_failure_is_recorded(page: Page) -> None:
    result = run_timed(TesseractExtractor(runner=FakeTesseract(returncode=1)), page)
    assert not result.ok
    assert result.error is not None
    assert "tesseract exited 1" in result.error


def test_missing_image_is_recorded(tmp_path: Path) -> None:
    missing = Page(page_id="p", image_path=tmp_path / "x.jpg", source_url="u", licence="PD")
    result = run_timed(TesseractExtractor(runner=FakeTesseract()), missing)
    assert result.error is not None
    assert "not downloaded" in result.error
