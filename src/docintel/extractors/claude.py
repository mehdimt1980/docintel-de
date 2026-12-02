"""Path B over a paid API: a Claude model reads the page image.

Same task as the local model (`multimodal.py`): one request per page returns the
transcription and the person records, with the same prompt and the same JSON
schema (enforced by the API's structured outputs), so the two differ only in the
model. Cost is the API list price times the tokens each request used, so the
results table shows real money per page.

The key is read by the Anthropic SDK from the environment (`ANTHROPIC_API_KEY`);
it never passes through this code.
"""

from __future__ import annotations

import json
from typing import Any

from docintel.extractors.multimodal import (
    DEFAULT_PROMPT,
    PROMPTS,
    RESPONSE_SCHEMA,
    encode_image,
    parse_response,
)
from docintel.schema import Page, PageResult

DEFAULT_MODEL = "claude-sonnet-5-5"

# Anthropic list prices in USD per million tokens (input, output), standard
# tier, prompts under 100K tokens. Checked 2026-12-02; update when they change.
# Output includes thinking tokens, which are billed as output.
PRICES_USD_PER_MTOK: dict[str, tuple[float, float]] = {
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-opus-5-5": (4.00, 20.00),
    "claude-haiku-5-5": (0.10, 0.50),
}


def _strict(schema: Any) -> Any:
    """Structured outputs need `additionalProperties: false` on every object."""
    if isinstance(schema, dict):
        out = {k: _strict(v) for k, v in schema.items()}
        if out.get("type") == "object":
            out["additionalProperties"] = False
        return out
    if isinstance(schema, list):
        return [_strict(v) for v in schema]
    return schema


OUTPUT_SCHEMA = _strict(RESPONSE_SCHEMA)


def cost_usd(model: str, tokens_in: int, tokens_out: int) -> float | None:
    prices = PRICES_USD_PER_MTOK.get(model)
    if prices is None:
        return None
    return (tokens_in * prices[0] + tokens_out * prices[1]) / 1_000_000


class ClaudeVisionExtractor:
    """Reads a page image with a Claude model through the Anthropic API."""

    def __init__(
        self,
        model: str = DEFAULT_MODEL,
        prompt: str = DEFAULT_PROMPT,
        max_side_px: int = 1920,
        effort: str = "low",
        client: Any = None,
    ) -> None:
        if prompt not in PROMPTS:
            raise ValueError(f"unknown prompt {prompt!r}; choose from {sorted(PROMPTS)}")
        self.model = model
        self.prompt = prompt
        self.max_side_px = max_side_px
        self.effort = effort
        self.name = f"api:{model}@{max_side_px}px:prompt-{prompt}:effort-{effort}"
        if client is None:
            import anthropic  # imported here so the local paths work without the SDK set up

            client = anthropic.Anthropic()
        self._client = client

    def request_args(self, page: Page) -> dict[str, Any]:
        image = encode_image(page.image_path, self.max_side_px)
        return {
            "model": self.model,
            "max_tokens": 16000,
            # Thinking stays adaptive (the model default); effort keeps it short.
            "output_config": {
                "effort": self.effort,
                "format": {"type": "json_schema", "schema": OUTPUT_SCHEMA},
            },
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {"type": "base64", "media_type": "image/png", "data": image},
                        },
                        {"type": "text", "text": PROMPTS[self.prompt]},
                    ],
                }
            ],
        }

    def run(self, page: Page) -> PageResult:
        response = self._client.messages.create(**self.request_args(page))
        usage = response.usage
        tokens_in = int(usage.input_tokens)
        tokens_out = int(usage.output_tokens)
        # No server-side fallback to another model: a benchmark row must come from
        # one model. A refusal or a cut-off answer is recorded as this page's error.
        if response.stop_reason != "end_turn":
            raise ValueError(f"stop_reason={response.stop_reason}")
        content = next(b.text for b in response.content if b.type == "text")
        try:
            payload = json.loads(content)
        except json.JSONDecodeError as exc:
            raise ValueError(f"model did not return JSON: {content[:200]!r}") from exc
        text, records, warnings = parse_response(payload)
        return PageResult(
            page_id=page.page_id,
            extractor=self.name,
            text=text,
            records=records,
            latency_s=0,  # set by run_timed
            cost_usd=cost_usd(self.model, tokens_in, tokens_out),
            cost_basis="API list price",
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            raw={"content": content, "warnings": warnings, "request_id": response.id},
        )
