"""HTTP client for Wikimedia sites, polite by default.

Wikimedia asks automated clients to send a descriptive User-Agent with contact
details. Set `DOCINTEL_USER_AGENT` to one that names you, for example
`docintel-de/0.1 (https://github.com/you/docintel-de; you@example.org)`.
"""

from __future__ import annotations

import os
import time
from typing import Any

import httpx

DEFAULT_USER_AGENT = "docintel-de/0.1 (research pipeline; httpx)"


def make_client(timeout_s: float = 60) -> httpx.Client:
    user_agent = os.environ.get("DOCINTEL_USER_AGENT", DEFAULT_USER_AGENT)
    return httpx.Client(
        headers={"User-Agent": user_agent}, timeout=timeout_s, follow_redirects=True
    )


def get(
    client: httpx.Client,
    url: str,
    params: dict[str, Any] | None = None,
    retries: int = 6,
    pause_s: float = 1.0,
) -> httpx.Response:
    """GET with backoff on HTTP 429/503, honouring Retry-After. Pauses after every call."""
    for attempt in range(retries + 1):
        response = client.get(url, params=params)
        if response.status_code not in (429, 503) or attempt == retries:
            response.raise_for_status()
            time.sleep(pause_s)
            return response
        retry_after = response.headers.get("Retry-After", "")
        time.sleep(int(retry_after) if retry_after.isdigit() else 10 * (attempt + 1))
    raise AssertionError("unreachable")
