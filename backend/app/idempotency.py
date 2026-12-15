"""Compare client retry keys without retaining their original values."""
import hmac

from .storage import object_map_key

def fingerprint(actor_id: str, key: str, *, secret: bytes | None = None) -> str:
    # The prefix is outside the accepted header alphabet, including for legacy keys.
    message = f"idempotency/v1/{actor_id}/{key}".encode()
    return "~" + hmac.digest(object_map_key() if secret is None else secret, message, "sha256").hex()
