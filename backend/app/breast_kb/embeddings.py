"""Optional local embeddings. Call the synchronous provider from a worker thread."""
import json
import os
from dataclasses import dataclass
from typing import Protocol
from urllib.parse import urlsplit

import httpx
import numpy as np

_MAX_RESPONSE_BYTES = 16 * 1024 * 1024


def _validate_url(base_url: str) -> str:
    parts = urlsplit(base_url.strip())
    if (parts.scheme not in ("http", "https") or not parts.hostname
            or parts.username is not None or parts.password is not None or parts.fragment):
        raise EmbeddingUnavailable("Invalid embedding URL")
    return base_url.strip().rstrip("/")


def _timeout() -> float:
    raw = os.getenv("AGENT_KB_EMBEDDING_TIMEOUT_SECONDS")
    if not raw:
        return 3.0
    try:
        value = float(raw)
        return value if 0.1 <= value <= 120.0 else 3.0
    except ValueError:
        return 3.0


class EmbeddingUnavailable(Exception):
    pass


class EmbeddingProvider(Protocol):
    model_id: str
    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...
    def embed_query(self, text: str) -> list[float]: ...


def normalize(vector):
    values = np.asarray(vector, dtype=np.float64)
    if values.ndim != 1 or not values.size or not np.isfinite(values).all():
        raise ValueError("Invalid embedding")
    norm = np.linalg.norm(values)
    if not norm or not np.isfinite(norm):
        raise ValueError("Invalid embedding norm")
    return (values / norm).astype("<f4")


def pack(vector):
    return normalize(vector).tobytes()


def unpack(blob):
    return np.frombuffer(blob, dtype="<f4")


def min_similarity():
    try:
        value = float(os.getenv("AGENT_KB_EMBEDDING_MIN_SIM", "0.45"))
        if 0 <= value <= 1:
            return value
    except ValueError:
        pass
    return .45


@dataclass(frozen=True)
class OllamaEmbeddingProvider:
    base_url: str = "http://127.0.0.1:11434"
    model_id: str = "nomic-embed-text"

    def embed_documents(self, texts):
        url = _validate_url(self.base_url)
        if url.endswith("/v1"):
            url += "/embeddings"
        elif not url.endswith(("/api/embed", "/v1/embeddings")):
            url += "/api/embed"
        try:
            with httpx.Client(timeout=_timeout(), trust_env=False, follow_redirects=False) as client:
                with client.stream("POST", url, json={"model": self.model_id, "input": texts},
                                   headers={"Accept-Encoding": "identity"}) as response:
                    response.raise_for_status()
                    declared = response.headers.get("content-length")
                    if declared and int(declared) > _MAX_RESPONSE_BYTES:
                        raise ValueError("Embedding response too large")
                    if response.headers.get("content-encoding", "identity").lower() != "identity":
                        raise ValueError("Unexpected embedding encoding")
                    raw = bytearray()
                    for chunk in response.iter_bytes():
                        if len(raw) + len(chunk) > _MAX_RESPONSE_BYTES:
                            raise ValueError("Embedding response too large")
                        raw.extend(chunk)
                    body = json.loads(raw)
            if "embeddings" in body:
                vectors = body["embeddings"]
            else:
                items = sorted(body["data"], key=lambda item: item["index"])
                if [item["index"] for item in items] != list(range(len(texts))):
                    raise ValueError
                vectors = [item["embedding"] for item in items]
            if not isinstance(vectors, list) or not vectors or len(vectors) != len(texts):
                raise ValueError
            if any(not isinstance(v, list) or not v or len(v) != len(vectors[0])
                   or any(type(x) not in (int, float) for x in v) for v in vectors):
                raise ValueError
            return vectors
        except (httpx.HTTPError, httpx.InvalidURL, ValueError, KeyError, TypeError, IndexError) as exc:
            raise EmbeddingUnavailable from exc

    def embed_query(self, text):
        return self.embed_documents([text])[0]


def get_embedding_provider() -> EmbeddingProvider | None:
    if os.getenv("AGENT_KB_EMBEDDING_ENABLED", "0").strip().lower() not in {"1", "true", "yes", "on"}:
        return None
    url = os.getenv("AGENT_KB_EMBEDDING_URL", OllamaEmbeddingProvider.base_url).strip()
    model = os.getenv("AGENT_KB_EMBEDDING_MODEL", OllamaEmbeddingProvider.model_id).strip()
    return OllamaEmbeddingProvider(url, model) if url and model else None
