"""Exercise simultaneous retries with a separate, migrated SQLite database."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

from test_system import system, visit, upload, job


def simultaneous(action, count=8):
    start = Barrier(count, timeout=15)

    def run(i):
        start.wait()
        return action(i)

    with ThreadPoolExecutor(max_workers=count) as pool:
        return list(pool.map(run, range(count)))


def test_simultaneous_upload_and_workers(system):
    from app.tasks import execute
    client, actors = system
    _, encounter = visit(client, actors)
    key = uuid4().hex
    results = simultaneous(lambda _: upload(client, actors, encounter, key=key))
    assert all(response == results[0] for response in results)
    task = results[0]["task_id"]

    async def deliver():
        await asyncio.gather(*(execute(task) for _ in results))

    asyncio.run(deliver())
    assert job(client, actors, task)["status"] == "succeeded"
    audit = client.get(f"/v1/audit?target_id={task}", headers=actors["admin"]).json()
    for action in ("task_started", "ai_inference"):
        assert sum(row["action"] == action for row in audit) == 1


def test_simultaneous_appointment_and_cancellation(system):
    client, actors = system
    patient, _ = visit(client, actors)

    def send(body):
        return client.post(f"/v1/workflow/patients/{patient}/events", headers=actors["clinician"], json=body)

    booking = dict(kind="appointment", title="visit", date="2028-02-29T23:59:59-08:00", request_id=str(uuid4()))
    results = simultaneous(lambda _: send(booking))
    assert [r.status_code for r in results] == [201] * len(results)
    assert len({r.json()["id"] for r in results}) == 1
    cancel = dict(kind="appointment_cancel", title="cancel", related_id=results[0].json()["id"])
    responses = simultaneous(lambda _: send(dict(cancel, request_id=str(uuid4()))))
    assert sorted(r.status_code for r in responses) == [201] + [409] * (len(responses) - 1)


def test_parallel_kb_writes_and_search(system, tmp_path, monkeypatch):
    client, actors = system
    monkeypatch.setenv("AGENT_KB_PATH", str(tmp_path / "parallel.db"))
    headers = actors["clinician"]

    def add(i):
        return client.post("/v1/kb/documents/note", headers=headers, json=dict(
            title=f"随访计划 {i}", content=f"随访检查项目记录 {i}", scope="public", confirm_no_phi=True))

    docs = simultaneous(add)
    assert [r.status_code for r in docs] == [201] * len(docs)
    expected = {r.json()["id"] for r in docs}
    assert len(expected) == len(docs)
    results = simultaneous(lambda _: client.post("/v1/kb/search", headers=headers,
                                                 json={"query": "随访", "limit": 10}))
    for r in results:
        assert r.status_code == 200, r.text
        assert {hit["doc_id"] for hit in r.json()["results"]} == expected

def test_parallel_feedback_retries_schedule_only_once(system):
    client, actors = system
    patient, _ = visit(client, actors)
    doctor = actors["clinician"]
    assert client.put(f"/v1/patients/{patient}/breast-profile", headers=doctor, json={
        "lesion_nature": "malignant", "management_stage": "stage3_followup"}).status_code == 200
    url = f"/v1/workflow/patients/{patient}"

    def send(payload):
        return client.post(url + "/events", headers=doctor, json=payload)

    plan = send(dict(kind="followup_plan", title="schedule", date="2028-01-31T09:30:00+08:00",
                     request_id=str(uuid4()), tasks=[dict(title="monthly", frequency="monthly")]))
    assert plan.status_code == 201
    for related in (None, plan.json()["id"]):
        feedback = dict(kind="feedback", title="visit", related_id=related, request_id=str(uuid4()))
        responses = simultaneous(lambda _: send(feedback))
        assert [r.status_code for r in responses] == [201] * len(responses)
        assert len({r.json()["id"] for r in responses}) == 1
        assert send(feedback | {"notes": "different"}).status_code == 409
    events = client.get(url, headers=doctor).json()["events"]
    assert sum(event["kind"] == "feedback" for event in events) == 2
    plans = [e["detail"]["date"] for e in events if e["kind"] == "followup_plan"]
    assert len(plans) == 2 and "2028-02-29T09:30:00+08:00" in plans
