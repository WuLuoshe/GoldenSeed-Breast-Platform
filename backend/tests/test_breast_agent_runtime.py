from types import SimpleNamespace
from uuid import uuid4

import pytest

from test_breast_agent import ask, case, status, system


def test_registry(case):
    from app.breast_agent import runtime as r
    assert tuple(r.TOOL_BY_NAME) == (*r.LABELS, r.KB_TOOL)
    for role in ("clinician", "patient"):
        tools = status(case, role).json()["tools"]
        assert tools == [dict(name=n, label=label, roles=["screener", "clinician", "admin"] +
                              ([] if n in r.STAFF_ONLY else ["patient"]))
                         for n, label in r.LABELS.items() if role != "patient" or n not in r.STAFF_ONLY]
    assert all(s.tables and s.read_only for s in r.TOOL_SPECS)
    assert r.TOOL_BY_NAME[r.KB_TOOL].patient_kb_scopes == ("public",)


def test_precedence(case):
    missing = str(uuid4())
    assert ask(case, role="patient", patient_id=missing, intent="get_triage_status").status_code == 403
    assert ask(case, role="patient", patient_id=missing, expected_snapshot_id=None).status_code == 404
    assert ask(case, expected_snapshot_id="0"*64).status_code == 409
    assert ask(case, expected_snapshot_id=None).status_code == 422
    assert ask(case, role="patient", query_mode="kb", intent="get_triage_status").status_code == 200


def test_policy(case):
    from app.breast_agent import runtime as r
    from app.domain import Problem
    actor = SimpleNamespace(role="patient")
    for names, status_code in [((r.OVERVIEW,)*2, 422), ((r.KB_TOOL,), 422), ((r.TRIAGE,), 403),
                               (("unknown",), 422)]:
        stage = r.Stage1Plan.model_construct(tools=names, kb=False, source="regex")
        with pytest.raises(Problem) as exc:
            r.validate_stage1_plan(stage, actor, patient_context=True)
        assert exc.value.status_code == status_code
    for name, source in [(r.PROFILE, "derived_conflict"), (r.KB_TOOL, "kb_chunk")]:
        citation = SimpleNamespace(tool=name, source_type=source, kb_scope="clinical_staff")
        with pytest.raises(Problem) as exc:
            r.validate_tool_result(name, actor, SimpleNamespace(name=name, citations=[citation]))
        assert exc.value.code == "AGENT_POLICY_VIOLATION"
