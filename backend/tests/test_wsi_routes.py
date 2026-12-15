"""WSI annotations are scoped to the patient and slide, with per-viewer permissions."""
import json
from pathlib import Path
import secrets
import sqlite3

import httpx
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def wsi(tmp_path_factory):
    root = tmp_path_factory.mktemp("wsi")
    slides = root / "CAMELYON"
    slides.mkdir()
    for name in ("a.tif", "b.tif"):
        (slides / name).touch()
    (slides / "c.tiff").touch()
    (slides / "z bad.tif").touch()
    for dataset in ("ACROBAT", "BCNB"):
        (root / dataset).mkdir()
        (root / dataset / "a.tif").touch()
    with pytest.MonkeyPatch.context() as env:
        url = "sqlite+aiosqlite:///" + (root / "app.db").as_posix()
        env.setenv("DATABASE_URL", url)
        env.setenv("MIGRATION_DATABASE_URL", url)
        env.setenv("RUNTIME_DIR", str(root))
        env.setenv("WSI_DATA_DIR", str(root))
        env.setenv("OBJECT_MAP_KEY", "aa" * 32)
        passwords = {name: secrets.token_hex(24) for name in ("screener", "screener2", "clinician", "admin")}
        for name, password in passwords.items():
            env.setenv(f"{name.upper()}_PASSWORD", password)
        command.upgrade(Config("alembic.ini"), "head")
        from app import wsi_routes
        from app.main import app

        # Only the image dimensions are synthetic. Exercise the real catalog, auth and storage.
        env.setattr(wsi_routes, "slide_info", lambda dataset, slide_id: {"width": 400, "height": 300})
        with TestClient(app) as client:
            actors = {}
            for name, password in passwords.items():
                token = client.post("/v1/auth/token", json={"username": name, "password": password})
                assert token.status_code == 200, token.text
                actors[name] = {"Authorization": "Bearer " + token.json()["access_token"]}
            catalog = client.get("/v1/wsi/slides", headers=actors["screener"]).json()
            yield client, actors, [slide["id"] for slide in catalog]


def patient(client, actors):
    result = client.post("/v1/patients", headers=actors["screener"], json={"age": 45, "sex": "female"})
    assert result.status_code == 201, result.text
    return result.json()["id"]


def marks(pid, slide):
    return f"/v1/wsi/patients/{pid}/slides/CAMELYON/{slide}/marks"


def test_mark_permissions_are_calculated_per_viewer(wsi):
    client, actors, slides = wsi
    pid = patient(client, actors)
    url = marks(pid, slides[0])
    box = {"id": str(uuid4()), "x": 1, "y": 2, "width": 30, "height": 40}
    owner = actors["screener"]
    assert client.post(url, headers=owner, json={**box, "can_delete": True}).status_code == 422
    assert client.post(url, headers=owner, json=box).json() == {**box, "can_delete": True}
    for name, allowed in (("screener", True), ("clinician", False), ("admin", True)):
        assert client.get(url, headers=actors[name]).json() == [{**box, "can_delete": allowed}]
    events = client.get(f"/v1/workflow/patients/{pid}", headers=actors["clinician"]).json()["events"]
    assert next(e for e in events if e["id"] == box["id"])["detail"]["box"] == box
    target = url + "/" + box["id"]
    assert client.delete(target, headers=actors["clinician"]).status_code == 403
    assert client.delete(target, headers=actors["admin"]).status_code == 200
    assert client.get(url, headers=owner).json() == []


def test_mark_isolation_and_author_delete(wsi):
    client, actors, slides = wsi
    pid = patient(client, actors)
    url = marks(pid, slides[0])
    box = {"id": str(uuid4()), "x": 1, "y": 2, "width": 30, "height": 40}
    owner = actors["clinician"]
    assert client.post(url, headers=owner, json=box).status_code == 200
    assert client.get(url, headers=actors["screener2"]).status_code == 404
    for other in (marks(patient(client, actors), slides[0]), marks(pid, slides[1])):
        assert client.get(other, headers=owner).json() == []
        assert client.delete(other + "/" + box["id"], headers=owner).status_code == 404
    assert client.get(url, headers=owner).json() == [{**box, "can_delete": True}]
    assert client.delete(url + "/" + box["id"], headers=owner).status_code == 200
    assert client.get(url, headers=owner).json() == []


AI = "/v1/wsi/ai"
JOB = "a" * 64
IMAGE = "b" * 64 + ".jpg"


def test_ai_access_and_inputs(wsi):
    client, actors, slides = wsi
    pid = patient(client, actors)
    owner = actors["screener"]
    url = marks(pid, slides[0]).removesuffix("marks") + "ai-jobs"
    password = secrets.token_urlsafe(24)
    account = client.post(f"/v1/patients/{pid}/portal-account", headers=actors["admin"],
                          json={"password": password}).json()
    token = client.post("/v1/auth/token", json={"username": account["username"], "password": password})
    portal = {"Authorization": "Bearer " + token.json()["access_token"]}
    for path in (AI + "/health", AI + "/heatmaps/" + IMAGE, url + "/" + JOB):
        assert client.get(path, headers=portal).status_code == 403
    assert client.post(url, headers=portal).status_code == 403
    assert client.post(url, headers=actors["screener2"]).status_code == 404
    assert client.get(url + "/" + JOB, headers=actors["screener2"]).status_code == 404
    for slide in client.get("/v1/wsi/slides", headers=owner).json()[2:]:
        path = f"/v1/wsi/patients/{pid}/slides/{slide['dataset']}/{slide['id']}/ai-jobs"
        response = client.post(path, headers=owner)
        assert response.status_code == 422 and "GENBIO_UNSUPPORTED_SLIDE" in response.text
    for bad in ("..%5Csecret", JOB.upper(), JOB + "0", JOB[:-1], JOB + "%0A"):
        assert client.get(url + "/" + bad, headers=owner).status_code == 422
        assert client.get(AI + "/heatmaps/" + bad + ".jpg", headers=owner).status_code == 422


def test_ai_degraded(wsi, monkeypatch):
    from app import settings
    client, actors, slides = wsi
    owner = actors["screener"]
    url = marks(patient(client, actors), slides[0]).removesuffix("marks") + "ai-jobs"

    async def offline(*args, **kwargs):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(httpx.AsyncClient, "send", offline)
    for base, status in [("", "disabled"), ("http://localhost", "unavailable")]:
        monkeypatch.setattr(settings, "GENBIO_HE_URL", base)
        health = client.get(AI + "/health", headers=owner)
        assert health.status_code == 200 and health.json()["status"] == status
        assert not health.json()["available"] and health.json()["model_version"] is None
        response = client.post(url, headers=owner)
        assert response.status_code == 503 and "GENBIO_UNAVAILABLE" in response.text


def test_ai_proxy(wsi, monkeypatch):
    from app import settings
    client, actors, slides = wsi
    owner = actors["screener"]
    pid = patient(client, actors)
    url = marks(pid, slides[0]).removesuffix("marks") + "ai-jobs"
    job = dict(job_id=JOB, slide_id="a", status="queued",
               progress=dict(phase="queued", scored_tiles=0, total_tiles=None))
    result = dict(model_version="v", heatmap_url="/inference/heatmaps/" + IMAGE, width=400,
                  height=300, coordinate_level=0, scored_tiles=3, seconds=1, source="raw",
                  quick=[], expanded=[], low_fp=[], low_fp_calibration_target=0.1)

    async def send(self, request, **kwargs):
        assert "authorization" not in request.headers
        path = request.url.path
        if path == "/health":
            return httpx.Response(200, request=request, json=dict(status="ok", model_version="v"))
        if path == "/inference/heatmaps/" + IMAGE:
            return httpx.Response(200, request=request, content=b"jpeg", headers={"content-type": "image/jpeg"})
        if request.method == "POST":
            assert path == "/inference/jobs" and json.loads(request.content) == {"slide_id": "a"}
        else:
            assert path == "/inference/jobs/" + JOB
        return httpx.Response(202 if job["status"] == "queued" else 200, request=request, json=job)

    monkeypatch.setattr(settings, "GENBIO_HE_URL", "http://localhost")
    monkeypatch.setattr(httpx.AsyncClient, "send", send)
    assert client.get(AI + "/health", headers=owner).json()["available"]
    assert client.post(url, headers=owner).status_code == 202
    job.update(status="succeeded", result=result, progress=None)
    for response in (client.get(url + "/" + JOB, headers=owner), client.post(url, headers=owner)):
        assert response.status_code == 200, response.text
        assert response.json()["result"]["heatmap_url"] == AI + "/heatmaps/" + IMAGE
    image = client.get(AI + "/heatmaps/" + IMAGE, headers=owner)
    assert image.content == b"jpeg" and image.headers["content-type"] == "image/jpeg"
    assert client.get(marks(pid, slides[0]), headers=owner).json() == []
    assert client.get(url.replace(slides[0], slides[1]) + "/" + JOB, headers=owner).status_code == 404
    with sqlite3.connect(settings.RUNTIME / "app.db") as db:
        audits = db.execute("SELECT detail FROM audit_log WHERE action=? AND target_id=?",
                            ("wsi_ai_submitted", pid)).fetchall()
        assert len(audits) == 2 and all(json.loads(row[0])["job_id"] == JOB for row in audits)
        assert db.execute("SELECT count(*) FROM breast_workflow_event WHERE patient_id=?", (pid,)).fetchone() == (0,)
    result["heatmap_url"] = "https://example.org/" + IMAGE
    assert client.get(url + "/" + JOB, headers=owner).status_code == 503


def test_openapi_snapshot(wsi):
    client, actors, _ = wsi
    assert client.get("/openapi.json", headers=actors["admin"]).json() == json.loads(
        (Path(__file__).parents[1] / "docs/openapi.json").read_bytes())


def test_slide_read_precedes_write_reservation(wsi, monkeypatch):
    import threading
    from app import wsi_routes as routes
    client, actors, slides = wsi
    order = []
    reserve = routes.reserve_sqlite_write

    def read(dataset, slide_id):
        order.append(("read", threading.get_ident()))
        return {"width": 400, "height": 300}

    async def write(conn):
        order.append(("write", threading.get_ident()))
        await reserve(conn)

    monkeypatch.setattr(routes, "slide_info", read)
    monkeypatch.setattr(routes, "reserve_sqlite_write", write)
    box = {"id": str(uuid4()), "x": 1, "y": 2, "width": 30, "height": 40}
    url = marks(patient(client, actors), slides[0])
    assert client.post(url, headers=actors["clinician"], json=box).status_code == 200
    assert [step for step, _ in order] == ["read", "write"]
    assert order[0][1] != order[1][1]
