from uuid import uuid4

import pytest

from test_breast_agent import case, system, offline, status, ask


def test_projection(case):
    _, _, pid, eid, db = case
    image, event, author = [str(uuid4()) for _ in range(3)]
    db.execute("""insert into image(id,encounter_id,storage_key,source,media_type,capture_time,quality_status)
                  values(?,?,'hidden-key','synthetic','image/png',CURRENT_TIMESTAMP,'passed')""", (image, eid))
    db.execute("""insert into breast_workflow_event values(?,?,?,'clinician','document','报告',
                  '{"content":"payload","filename":"report","notes":"staff-secret"}',CURRENT_TIMESTAMP)""",
               (event, pid, author))
    db.commit()
    def snapshot():
        return status(case, "patient").json()["snapshot_id"]
    start = snapshot()
    db.execute("update image set storage_key='replacement' where id=?", (image,))
    db.execute("update breast_workflow_event set detail=json_set(detail,'$.content','NEW_CONTENT') where id=?", (event,))
    db.commit()
    assert snapshot() == start
    db.execute("update image set quality_status='rejected' where id=?", (image,))
    db.commit()
    assert snapshot() != start
    for role in ("patient", "clinician"):
        r = ask(case, "最近记录", role)
        assert "replacement" not in r.text and "NEW_CONTENT" not in r.text
        assert ("staff-secret" in r.text) == (role == "clinician")
        assert any(c["source_type"] == "image" for c in r.json()["citations"])
    review = ask(case, intent="get_pathology_review")
    assert "detail.filename" in review.text and "NEW_CONTENT" not in review.text


def test_triage(case):
    _, _, _, eid, db = case
    actor, task, assessment, override = [str(uuid4()) for _ in range(4)]
    db.execute("insert into triage_ruleset values('agent-test','{}',CURRENT_TIMESTAMP)")
    db.execute("""insert into ai_task(id,task_type,encounter_id,input_ref,requested_by,idempotency_key,
                  request_hash,status,retry_count,attempt,available_at,created_at)
                  values(?,'triage_support',?,'{}',?,'test',?,'succeeded',0,1,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)""",
               (task, eid, actor, "a"*64))
    db.execute("""insert into triage_assessment values(?,?,?,'{}','routine','agent-test','routine',CURRENT_TIMESTAMP)""",
               (assessment, eid, task))
    db.execute("insert into triage_override values(?,?,'urgent','reason',?,CURRENT_TIMESTAMP)", (override, assessment, actor))
    db.commit()
    data = ask(case, "查看分诊与复核状态").json()
    assert {eid, task, assessment, override} <= {c["source_id"] for c in data["citations"]}
    assert "triage_overridden" not in ask(case, "下一步", "patient").text


@pytest.mark.parametrize("question,expected", [
    ("最近有哪些记录", ["get_care_timeline"]), ("我的随访安排", ["get_followup_status"]),
    ("分型", ["get_clinical_profile"]), ("病理报告", ["get_pathology_review"]),
    ("分诊", ["get_triage_status"]), ("天气", [])])
def test_plan(case, question, expected):
    from app.breast_agent.service import plan
    assert plan(question, "auto", False, []) == expected


@pytest.mark.parametrize("answer", ["已安排随访", "已确认", "排除", "良性", "恶性", "建议手术", "记录abcdefabcdef", "review备注"])
def test_guard(case, answer):
    from app.breast_agent.guardrails import safe_answer
    assert not safe_answer(answer, {"病变性质": "待医生复核", "需人工复核": False,
                                    "档案已建立": False, "已有随访计划": False}, True)
