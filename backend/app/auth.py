import asyncio
import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID, uuid5, NAMESPACE_URL

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from . import settings as cfg
from .db import expire_quotas, now, engine, one
from .domain import fail, upsert
from .schema_v1 import upload_quota
from .schema_v4 import portal_account

ROLES = {"screener": "screener", "screener2": "screener", "clinician": "clinician", "admin": "admin"}
bearer = HTTPBearer(auto_error=False)
ISSUER = "breastcare-demo"
STAFF_PASSWORDS = {name: cfg.secret(f"{name.upper()}_PASSWORD") for name in ROLES}
configured = [password for password in STAFF_PASSWORDS.values() if password]
if (any(len(password.encode()) < 24 for password in configured)
        or len(set(configured)) != len(configured)):
    raise RuntimeError("Configured staff passwords must be distinct and at least 24 bytes")

def account_id(name):
    return str(uuid5(NAMESPACE_URL, ISSUER + "/" + name))

def login_rate_key(client_host: str, minute: int) -> str:
    digest = hmac.digest(cfg.JWT_SECRET.encode(), f"login-rate/v2/{minute}/{client_host}".encode(), "sha256")
    return str(UUID(bytes=digest[:16]))

def staff_version(name, password):
    return hmac.digest(cfg.JWT_SECRET.encode(), f"staff/v1/{name}/{password}".encode(), "sha256").hex()

@dataclass(frozen=True)
class Actor:
    id: str
    role: str
    patient_id: str | None = None

def _password_digest(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1, dklen=32)

async def hash_portal_password(password):
    salt = secrets.token_bytes(16)
    digest = await asyncio.to_thread(_password_digest, password, salt)
    return f"{salt.hex()}:{digest.hex()}"

async def _portal(name):
    async with engine.connect() as conn:
        return await one(conn, portal_account, portal_account.c.username == name)

async def login(name, password):
    claims = {}
    if name.startswith("pt_"):
        account = await _portal(name)
        salt, expected = account.password_hash.split(":") if account else ("0" * 32, "0" * 64)
        digest = await asyncio.to_thread(_password_digest, password, bytes.fromhex(salt))
        match = hmac.compare_digest(digest.hex(), expected) and account is not None
    else:
        expected = STAFF_PASSWORDS.get(name)
        match = bool(expected) and hmac.compare_digest(password.encode(), expected.encode())
        if match:
            claims["staff_version"] = staff_version(name, expected)
    if not match:
        fail(401, "INVALID_CREDENTIALS", "Invalid credentials")
    return issue_token(name, claims)


def issue_token(name, claims):
    t = now()
    claims.update(sub=name, iss=ISSUER, aud="breastcare-api", iat=t, exp=t + timedelta(minutes=30))
    return jwt.encode(claims, cfg.JWT_SECRET, algorithm="HS256")

async def principal(token: HTTPAuthorizationCredentials | None = Depends(bearer)):
    try:
        claims = jwt.decode(token.credentials if token else "", cfg.JWT_SECRET, algorithms=["HS256"],
                            issuer=ISSUER, audience="breastcare-api", options={"require": ["sub","exp","iat"]})
        name = claims["sub"]
        if name in ROLES:
            expected = STAFF_PASSWORDS[name]
            version = claims.get("staff_version")
            if expected and isinstance(version, str) and hmac.compare_digest(
                version.encode(), staff_version(name, expected).encode()
            ):
                return Actor(account_id(name), ROLES[name])
        account = await _portal(name) if name.startswith("pt_") else None
        if account:
            return Actor(account.id, "patient", account.patient_id)
    except (jwt.InvalidTokenError, KeyError):
        fail(401, "UNAUTHENTICATED", "Valid bearer token required")
    fail(401, "UNAUTHENTICATED", "Valid bearer token required")

def roles(*allowed):
    async def check(actor: Actor = Depends(principal)):
        if actor.role not in allowed:
            fail(403, "FORBIDDEN", "Role not permitted")
        return actor
    return check

async def rate_limit_login(client_host):
    minute = int(now().timestamp() // 60)
    await rate_limit(login_rate_key(client_host, minute), 20, minute=minute)

async def rate_limit(actor_id, maximum, *, minute=None):
    if minute is None:
        minute = int(now().timestamp() // 60)
    async with engine.begin() as conn:
        await expire_quotas(conn, minute)
        query = upsert(conn, upload_quota).values(actor_id=actor_id, minute=minute, used=1)
        used = await conn.scalar(query.on_conflict_do_update(
            index_elements=["actor_id", "minute"], set_={"used": upload_quota.c.used + 1},
            where=upload_quota.c.used < maximum).returning(upload_quota.c.used))
        if used is None:
            fail(429, "RATE_LIMITED", "Rate limit exceeded; retry next minute")
