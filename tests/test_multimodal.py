import base64
import io
import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from PIL import Image

from docintel.extractors import Extractor, run_timed
from docintel.extractors.multimodal import OllamaVisionExtractor, encode_image, parse_response
from docintel.schema import Page, PartialDate


@pytest.fixture
def page(tmp_path: Path) -> Page:
    path = tmp_path / "page.png"
    Image.new("RGB", (3000, 2000), "white").save(path)
    return Page(page_id="p1", image_path=path, source_url="https://example.org", licence="PD")


def _fake_ollama(content: str, seen: list[dict[str, Any]]) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={"message": {"content": content}, "prompt_eval_count": 900, "eval_count": 120},
        )

    return httpx.Client(base_url="http://ollama.test", transport=httpx.MockTransport(handler))


def test_encode_image_limits_the_longer_side(page: Page) -> None:
    data = base64.b64decode(encode_image(page.image_path, max_side_px=600))
    with Image.open(io.BytesIO(data)) as img:
        assert img.size == (600, 400)


def test_extractor_sends_image_schema_and_deterministic_options(page: Page) -> None:
    seen: list[dict[str, Any]] = []
    content = json.dumps({"text": "Leipzig", "persons": []})
    extractor = OllamaVisionExtractor(
        max_side_px=500, prompt="v1", client=_fake_ollama(content, seen)
    )
    assert isinstance(extractor, Extractor)

    result = run_timed(extractor, page)

    body = seen[0]
    assert body["model"] == "qwen3.5:4b"
    assert body["think"] is False
    assert body["options"]["temperature"] == 0
    assert body["format"]["required"] == ["text", "persons"]
    assert len(body["messages"][0]["images"]) == 1
    assert result.ok
    assert result.text == "Leipzig"
    assert (result.tokens_in, result.tokens_out) == (900, 120)
    assert result.cost_basis == "local compute"
    assert result.extractor == "vlm:qwen3.5:4b@500px"


def test_extractor_parses_person_records(page: Page) -> None:
    content = json.dumps(
        {
            "text": "...",
            "persons": [
                {
                    "name": "Johann Müller",
                    "birth_date": "1712-03-12",
                    "birth_place": "Leipzig",
                    "death_date": "~1780",
                    "death_place": " ",
                }
            ],
        }
    )
    result = run_timed(OllamaVisionExtractor(client=_fake_ollama(content, [])), page)
    (person,) = result.records
    assert person.name == "Johann Müller"
    assert person.birth_date == PartialDate(year=1712, month=3, day=12)
    assert person.death_date == PartialDate(year=1780, approximate=True)
    assert person.birth_place == "Leipzig"
    assert person.death_place is None


def test_non_json_reply_becomes_a_recorded_error(page: Page) -> None:
    result = run_timed(OllamaVisionExtractor(client=_fake_ollama("sorry", [])), page)
    assert not result.ok
    assert result.error is not None
    assert "did not return JSON" in result.error


def test_parse_response_drops_bad_dates_and_nameless_persons() -> None:
    text, records, warnings = parse_response(
        {
            "text": "x",
            "persons": [
                {"name": "A", "birth_date": "12. März 1712", "death_date": "1780-02-30"},
                {"name": "", "birth_date": "1700"},
            ],
        }
    )
    assert text == "x"
    assert [r.name for r in records] == ["A"]
    assert records[0].birth_date is None
    assert records[0].death_date is None
    assert len(warnings) == 3


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("1650", PartialDate(year=1650)),
        ("~1650-03", PartialDate(year=1650, month=3, approximate=True)),
        (" 1650-03-12 ", PartialDate(year=1650, month=3, day=12)),
    ],
)
def test_partial_date_from_iso(value: str, expected: PartialDate) -> None:
    assert PartialDate.from_iso(value) == expected


@pytest.mark.parametrize("value", ["", "um 1650", "1650/51", "1650-3-x", "1-2-3-4"])
def test_partial_date_from_iso_rejects_other_forms(value: str) -> None:
    with pytest.raises(ValueError):
        PartialDate.from_iso(value)


def test_prompt_versions_have_their_own_names_and_text(page: Page) -> None:
    seen: list[dict[str, Any]] = []
    content = json.dumps({"text": "", "persons": []})
    v1 = OllamaVisionExtractor(prompt="v1", client=_fake_ollama(content, seen))
    v2 = OllamaVisionExtractor(prompt="v2", client=_fake_ollama(content, seen))
    v1.run(page)
    v2.run(page)
    assert v1.name == "vlm:qwen3.5:4b@1600px"  # unchanged, so stored v1 results still match
    assert v2.name == "vlm:qwen3.5:4b@1600px:prompt-v2"
    assert seen[0]["messages"][0]["content"] != seen[1]["messages"][0]["content"]
    assert "Johann Gottfried G." in seen[1]["messages"][0]["content"]


def test_unknown_prompt_is_refused() -> None:
    with pytest.raises(ValueError, match="unknown prompt"):
        OllamaVisionExtractor(prompt="v9")
