"""WSI annotations are scoped to the patient and slide, with per-viewer permissions."""
import secrets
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
