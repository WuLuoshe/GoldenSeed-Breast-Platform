"""Only this adapter knows physical object names or the object store SDK."""
import asyncio
import base64
import io
import os
from pathlib import Path
from typing import Protocol
from uuid import UUID

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from . import settings as cfg

LANES = {"raw": "breastcare-originals", "deidentified": "breastcare-deidentified"}

class Store(Protocol):
    async def put(self, lane: str, key: str, data: bytes) -> None: ...
    async def get(self, lane: str, key: str) -> bytes: ...
    async def remove(self, lane: str, key: str) -> None: ...

class Filesystem:
    def path(self, lane, key):
        return cfg.RUNTIME / LANES[lane] / str(UUID(key))

    async def put(self, lane, key, data):
        path = self.path(lane,key)
        def write():
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
            with os.fdopen(fd, "wb") as file:
                file.write(data)
        await asyncio.to_thread(write)

    async def get(self, lane, key):
        return await asyncio.to_thread(self.path(lane,key).read_bytes)

    async def remove(self, lane, key):
        await asyncio.to_thread(self.path(lane,key).unlink, missing_ok=True)

class MinIO:
    def __init__(self):
        from minio import Minio
        import urllib3
        endpoint = os.getenv("MINIO_ENDPOINT", "minio:9000")
        if endpoint.split(":")[0] not in {"minio", "localhost", "127.0.0.1"}:
            raise RuntimeError("Only the local MinIO endpoint is allowed")
        self.client = Minio(endpoint, access_key=os.environ["MINIO_ROOT_USER"],
                            secret_key=os.environ["MINIO_ROOT_PASSWORD"], secure=False,
                            http_client=urllib3.PoolManager(timeout=urllib3.Timeout(connect=2, read=4), retries=False))
    async def put(self, lane, key, data):
        await asyncio.to_thread(self.client.put_object, LANES[lane], key, io.BytesIO(data), len(data))
    async def get(self, lane, key):
        def read():
            response = self.client.get_object(LANES[lane], key)
            try:
                return response.read()
            finally:
                response.close()
                response.release_conn()
        return await asyncio.to_thread(read)
    async def remove(self, lane, key):
        await asyncio.to_thread(self.client.remove_object, LANES[lane], key)

def storage() -> Store:
    if cfg.STORAGE_BACKEND == "filesystem":
        return Filesystem()
    if cfg.STORAGE_BACKEND == "minio":
        return MinIO()
    raise RuntimeError("Unknown STORAGE_BACKEND")

def object_map_key():
    configured = cfg.secret("OBJECT_MAP_KEY")
    if not configured:
        raise RuntimeError("Use scripts.local or configure OBJECT_MAP_KEY / OBJECT_MAP_KEY_FILE")
    key = bytes.fromhex(configured)
    if len(key) != 32:
        raise RuntimeError("OBJECT_MAP_KEY must encode exactly 32 bytes")
    return key

def cipher():
    return AESGCM(object_map_key())

def seal(image_id, object_id, lane):
    nonce = os.urandom(12)
    payload = f"{lane}:{object_id}".encode()
    return base64.urlsafe_b64encode(nonce + cipher().encrypt(nonce, payload, image_id.encode())).decode()

def unseal(image_id, token):
    data = base64.urlsafe_b64decode(token)
    lane, object_id = cipher().decrypt(data[:12], data[12:], image_id.encode()).decode().split(":")
    return lane, str(UUID(object_id))
