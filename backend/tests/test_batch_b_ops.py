"""Batch B operations checks: pCR core import, health cap exemption, migration 0011, Docker runtime."""
import asyncio
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"


def test_pcr_routes_use_self_contained_core():
    from app import breast_pcr_routes
    from app.breast_pcr_core import contracts, report_compare

    source = Path(breast_pcr_routes.__file__).read_text(encoding="utf-8")
    assert "ai_models" not in source
    assert "breast_pcr_core" in source
    assert breast_pcr_routes.compare_reports is report_compare.compare_reports
    assert breast_pcr_routes.build_compare_block is contracts.build_compare_block
    assert breast_pcr_routes.compare_reports.__module__ == "app.breast_pcr_core.report_compare"
    assert breast_pcr_routes.build_compare_block.__module__ == "app.breast_pcr_core.contracts"
    result = breast_pcr_routes.compare_reports({"er_percent": 0}, {"er_percent": 30}, "pid")
    er = next(row for row in result["rows"] if row["field"] == "er_percent")
    assert er["change"] == "增加" and "无法计算" in er["note"]
    assert result["patient_id"] == "pid"


def test_http_guard_exempts_health_from_active_cap():
    from httpx import ASGITransport, AsyncClient
    from app import http_guard

    calls = []
    seen_active = []

    async def inner(scope, receive, send):
        calls.append((scope["method"], scope["path"]))
        seen_active.append(guard.active)
        await send({
            "type": "http.response.start",
            "status": 200,
            "headers": [(b"content-type", b"application/json")],
        })
        await send({"type": "http.response.body", "body": b'{"status":"ok"}'})

    guard = http_guard.HTTPGuard(inner)
    guard.active = http_guard.ACTIVE_REQUESTS

    async def check():
        async with AsyncClient(transport=ASGITransport(app=guard), base_url="http://test") as client:
            for method in ("GET", "HEAD"):
                response = await client.request(method, "/health")
                assert response.status_code == 200
                assert response.headers["cache-control"] == "no-store"
            assert calls == [("GET", "/health"), ("HEAD", "/health")]
            assert seen_active == [http_guard.ACTIVE_REQUESTS, http_guard.ACTIVE_REQUESTS]
            assert guard.active == http_guard.ACTIVE_REQUESTS

            blocked = await client.get("/v1/ping")
            assert blocked.status_code == 503
            assert blocked.json()["detail"]["code"] == "NOT_READY"
            assert blocked.headers["cache-control"] == "no-store"
            assert calls == [("GET", "/health"), ("HEAD", "/health")]
            assert guard.active == http_guard.ACTIVE_REQUESTS

            blocked_health_post = await client.post("/health")
            assert blocked_health_post.status_code == 503

            guard.active = 0
            allowed = await client.get("/v1/ping")
            assert allowed.status_code == 200
            assert seen_active[-1] == 1
            assert guard.active == 0

    asyncio.run(check())


def test_migration_0011_chains_from_0010_and_matches_health_revision():
    from app import main

    path = BACKEND / "migrations" / "versions" / "0011_breast_workflow_delete_grant.py"
    spec = importlib.util.spec_from_file_location("migration_0011", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.revision == "0011"
    assert module.down_revision == "0010"
    assert module.revision == main.EXPECTED_ALEMBIC_REVISION
    assert callable(module.upgrade) and callable(module.downgrade)


def test_docker_runtime_directory_and_compose_volume():
    dockerfile = (BACKEND / "Dockerfile").read_text(encoding="utf-8")
    assert "RUNTIME_DIR=/srv/breastcare/runtime" in dockerfile
    assert "chown breastcare:breastcare /srv/breastcare/runtime" in dockerfile
    compose = (ROOT / "compose.yaml").read_text(encoding="utf-8")
    assert "runtime_data:/srv/breastcare/runtime" in compose
    assert "runtime_data: {}" in compose
    assert "RUNTIME_DIR: /srv/breastcare/runtime" in compose
