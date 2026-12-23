"""Optional outbound mirror. Remote data never grants access or overrides local state."""
import os
from urllib.parse import quote, urlsplit

import httpx

from . import guard


async def mirror(item, *, transport=None):
    url = os.getenv("AGENT_HINDSIGHT_URL", "").strip().rstrip("/")
    if not url:
        return
    try:
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.hostname or parts.query or parts.fragment:
            return
        content = guard.clean(item["content"])
        bank = quote(item["bank_id"], safe="")
        async with httpx.AsyncClient(timeout=3, trust_env=False, transport=transport) as client:
            response = await client.post(
                f"{url}/v1/default/banks/{bank}/memories",
                json={"items": [{"content": content, "document_id": item["id"]}]},
            )
            response.raise_for_status()
            response.json()
    except Exception:
        # Never include payloads or remote error bodies in logs.
        return
