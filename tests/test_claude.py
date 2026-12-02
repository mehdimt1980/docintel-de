import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from PIL import Image

from docintel.extractors import Extractor, run_timed
from docintel.extractors.claude import OUTPUT_SCHEMA, ClaudeVisionExtractor, cost_usd
from docintel.schema import Page, PartialDate


@pytest.fixture
def page(tmp_path: Path) -> Page:
    path = tmp_path / "page.png"
    Image.new("RGB", (3000, 2000), "white").save(path)
    return Page(page_id="p1", image_path=path, source_url="https://example.org", licence="PD")


class FakeMessages:
    def __init__(self, content: str, stop_reason: str = "end_turn") -> None:
        self.content = content
        self.stop_reason = stop_reason
        self.seen: list[dict[str, Any]] = []

    def create(self, **kwargs: Any) -> SimpleNamespace:
        self.seen.append(kwargs)
        return SimpleNamespace(
            id="msg_test",
            stop_reason=self.stop_reason,
            usage=SimpleNamespace(input_tokens=3000, output_tokens=2000),
            content=[
                SimpleNamespace(type="thinking", thinking=""),
                SimpleNamespace(type="text", text=self.content),
            ],
        )


def fake_client(content: str, stop_reason: str = "end_turn") -> SimpleNamespace:
    return SimpleNamespace(messages=FakeMessages(content, stop_reason))


def test_request_sends_image_prompt_and_strict_schema(page: Page) -> None:
    payload = {
        "text": "Leipzig",
        "persons": [
            {
                "name": "Johann G.",
                "birth_date": "1726-06-14",
                "birth_place": "Langenau",
                "death_date": None,
                "death_place": None,
            }
        ],
    }
    client = fake_client(json.dumps(payload))
    extractor = ClaudeVisionExtractor(client=client)
    assert isinstance(extractor, Extractor)

    result = run_timed(extractor, page)

    sent = client.messages.seen[0]
    assert sent["model"] == "claude-sonnet-5-5"
    assert sent["output_config"]["effort"] == "low"
    assert sent["output_config"]["format"]["schema"] == OUTPUT_SCHEMA
    blocks = sent["messages"][0]["content"]
    assert blocks[0]["type"] == "image" and blocks[1]["type"] == "text"
    assert "temperature" not in sent  # rejected by current models
    assert result.ok, result.error
    assert result.extractor == "api:claude-sonnet-5-5@1920px:prompt-v2:effort-low"
    assert result.records[0].birth_date == PartialDate(year=1726, month=6, day=14)
    assert (result.tokens_in, result.tokens_out) == (3000, 2000)
    assert result.cost_usd == pytest.approx(0.026)  # 3000 x $2/M + 2000 x $10/M
    assert result.cost_basis == "API list price"


def test_every_object_in_the_schema_is_closed() -> None:
    assert OUTPUT_SCHEMA["additionalProperties"] is False
    assert OUTPUT_SCHEMA["properties"]["persons"]["items"]["additionalProperties"] is False


@pytest.mark.parametrize("stop_reason", ["refusal", "max_tokens"])
def test_refusal_or_cut_off_is_an_error_not_a_result(page: Page, stop_reason: str) -> None:
    extractor = ClaudeVisionExtractor(client=fake_client("{}", stop_reason))
    result = run_timed(extractor, page)
    assert not result.ok
    assert stop_reason in (result.error or "")


def test_cost_of_unknown_model_is_not_guessed() -> None:
    assert cost_usd("claude-unknown", 1000, 1000) is None


def test_unknown_prompt_is_refused() -> None:
    with pytest.raises(ValueError, match="unknown prompt"):
        ClaudeVisionExtractor(prompt="v9", client=fake_client("{}"))
