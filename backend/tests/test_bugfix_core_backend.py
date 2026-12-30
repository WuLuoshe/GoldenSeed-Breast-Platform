"""Regression coverage for workflow, report extraction, comparison and deployment."""
import io
import re
import runpy
import zipfile
import zlib
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from psycopg import pq
from sqlalchemy.engine import make_url

from test_breast_triage import _make_patient, system

BACKEND = Path(__file__).resolve().parents[1]


def test_input_boundaries(system):
    client, actors = system
    pid = _make_patient(client, actors)
    headers = actors["clinician"]
    compare = f"/v1/patients/{pid}/pcr-compare"
    for body in ({"baseline": {"er_status": "   "}, "post": {}},
                 {"baseline": {}, "post": {"ypN": "\t "}},
                 {"baseline": {"grade": 2.0}, "post": {}},
                 {"baseline": {"grade": 2.5}, "post": {"grade": 3}}):
        assert client.post(compare, headers=headers, json=body).status_code == 422
    result = client.post(compare, headers=headers, json={
        "baseline": {"grade": 2, "cn_stage": " 0 "}, "post": {"grade": 3, "cn_stage": "1"}})
    assert result.status_code == 200
    rows = {r["field"]: r for r in result.json()["rows"]}
    assert rows["grade"]["change"] == "分级升级"
    assert rows["cn_stage"]["baseline"] == "0"

    events = f"/v1/workflow/patients/{pid}/events"
    for patch in ({"notes": "x\x00y"}, {"date": "0001-01-01T00:00:00+08:00"},
                  {"date": "9999-12-31T23:59:59-08:00"}):
        body = {"kind": "appointment", "title": "visit", "date": "2027-01-01T00:00:00Z", **patch}
        assert client.post(events, headers=headers, json=body).status_code == 422

    assert client.put(f"/v1/patients/{pid}/breast-profile", headers=headers, json={
        "lesion_nature": "malignant", "management_stage": "stage2_malignant",
        "pcr_response": "pending"}).status_code == 200
    for titles in (["  "], ["visit", " visit "]):
        body = {"kind": "followup_plan", "title": "plan", "date": "2027-01-01T00:00:00Z",
                "request_id": str(uuid4()), "tasks": [{"title": t, "frequency": "once"} for t in titles]}
        assert client.post(events, headers=headers, json=body).status_code == 422


def test_workflow_role_grants(monkeypatch):
    migration = runpy.run_path(str(BACKEND / "migrations/versions/0011_breast_workflow_delete_grant.py"))
    statements = []
    context = SimpleNamespace(dialect=SimpleNamespace(name="postgresql"))
    monkeypatch.setattr(migration["op"], "get_context", lambda: context)
    monkeypatch.setattr(migration["op"], "execute", statements.append)
    for dialect in ("postgresql", "sqlite"):
        context.dialect.name = dialect
        migration["upgrade"]()
        migration["downgrade"]()
    grant, revoke = statements
    assert "GRANT UPDATE, DELETE ON breast_workflow_event TO breastcare_app" in grant
    assert "REVOKE UPDATE, DELETE ON breast_workflow_event FROM breastcare_app" in revoke
    assert all("IF EXISTS" in sql and "pg_roles" in sql for sql in statements)


@pytest.mark.parametrize("word,symbol", [
    ("小于", "<"), ("大于", ">"), ("不超过", "<="), ("不大于", "<="), ("至多", "<="),
    ("不少于", ">="), ("不小于", ">="), ("至少", ">="), ("约", "约"), ("<", "<")])
def test_qualified_ki67(word, symbol):
    from app.breast_rules import extract, infer_subtype
    fields = extract(f"ER:阳性 PR:阳性 HER2:1+ Ki-67:{word}20%")
    assert fields["ki67_raw"] == symbol + "20%" and fields["ki67"] is None
    assert infer_subtype(fields)[0] == "unknown"
    assert infer_subtype(dict(fields, ki67=20))[0] == "luminal_b_her2_negative"


@pytest.mark.parametrize("t,n,m", [("T1", "N0", "M10"), ("T1", "N15", "M1"),
                                   ("T5", "N0", "M1"), ("T11", "N0", "M1")])
def test_invalid_stage(t, n, m):
    from app.breast_rules import extract, infer_stage
    assert extract(t + n + m)["tnm_m"] is None
    assert infer_stage(dict(tnm_t=t, tnm_n=n, tnm_m=m))[0] == "unknown"
    assert infer_stage(extract("pT1N0(sn)M1。"))[0] == "IV"


@pytest.mark.parametrize("text", ["报告日期:2026/12/26", "2/5", "淋巴结 6/5", "淋巴结 0/0",
                                  "淋巴结 1/1000", "淋巴结 日期 12/26/2026"])
def test_lymph_counts(text):
    from app.breast_rules import extract
    fields = extract(text)
    assert fields["lymph_positive"] is fields["lymph_examined"] is None
    valid = extract("淋巴结转移情况：2/15")
    assert (valid["lymph_positive"], valid["lymph_examined"]) == (2, 15)


@pytest.mark.parametrize("field,before,after,change,note", [
    ("ki67_percent", "0.001%", "0.002%", "增加", "Δ=0.001（+100.0%）"),
    ("er_percent", "3%", "3.3%", "增加", "+10.0%"),
    ("pr_percent", 3, 2.7, "减少", "-10.0%"),
    ("cn_stage", "0", "1", "有变化", ""), ("ct_stage", "1", "0", "有变化", ""),
    ("molecular_subtype", "0", "1", "有变化", ""),
    ("er_status", "0", "1", "转阳", ""), ("pr_status", "1", "0", "转阴", ""),
    ("grade", "G2-3", "G2", "待核对", ""), ("grade", 2.5, 3, "待核对", ""),
    ("grade", "G3", "2", "分级降级", "")])
def test_compare(field, before, after, change, note):
    from app.breast_pcr_core.report_compare import compare_reports
    rows = compare_reports({field: before}, {field: after})["rows"]
    row = next(r for r in rows if r["field"] == field)
    assert change in row["change"] and note in row["note"]


@pytest.mark.parametrize("error", [EOFError, zlib.error])
def test_corrupt_ct_stream(monkeypatch, error):
    from app.ct_volume import CTInputError, reconstruct
    payload = io.BytesIO()
    with zipfile.ZipFile(payload, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in ("a", "b"):
            archive.writestr(name, b"data")

    def corrupt(*args):
        raise error("broken stream")

    monkeypatch.setattr(zipfile.ZipExtFile, "read", corrupt)
    with pytest.raises(CTInputError) as exc:
        reconstruct(payload.getvalue())
    assert isinstance(exc.value.__cause__, error)


@pytest.mark.parametrize("directory", [BACKEND, BACKEND.parent])
@pytest.mark.parametrize("key,role", [("DATABASE_URL", "app"), ("MIGRATION_DATABASE_URL", "owner")])
def test_compose_libpq_password(directory, key, role, monkeypatch):
    compose = (directory / "compose.yaml").read_text(encoding="utf-8")
    match = re.search(rf"^( *){key}: (\S+)\n\1PGPASSWORD: (.+)$", compose, re.M)
    assert match and match[3].startswith("${POSTGRES_" + role.upper() + "_PASSWORD:?")
    url = make_url(match[2])
    assert (url.host, url.username, url.password) == ("postgres", "breastcare_" + role, None)
    secret = "a@b:/?#%"
    monkeypatch.setenv("PGPASSWORD", secret)
    defaults = {opt.keyword: opt.val for opt in pq.Conninfo.get_defaults()}
    assert defaults[b"password"] == secret.encode()
