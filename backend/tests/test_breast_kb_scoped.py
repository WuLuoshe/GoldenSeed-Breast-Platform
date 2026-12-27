from uuid import uuid4

from test_system import system
from test_breast_agent import case, ask
from test_breast_kb_agent import isolated, kb


def documents(case):
    client, headers, *_ = case
    docs = client.get("/v1/kb/documents", headers=headers["clinician"]).json()["items"]
    return {doc["scope"]: doc["id"] for doc in docs}


def test_scope_intersection_and_top_k(case, isolated):
    ids = documents(case)
    client, headers, *_ = case

    def search(selected, role="clinician", **extra):
        response = client.post("/v1/kb/search", headers=headers[role],
                               json=dict(query="随访", kb_doc_ids=selected, **extra))
        assert response.status_code == 200, response.text
        return [row["doc_id"] for row in response.json()["results"]]

    full = search(None)
    assert len(full) == 2
    assert search([]) == []
    assert search([full[-1]], limit=1) == [full[-1]]
    assert search(list(ids.values()), "patient") == [ids["public"]]
    assert search([ids["clinical_staff"]], scopes=["public"]) == []
    assert search([ids["clinical_staff"]], "patient") == search([str(uuid4())], "patient") == []


def test_agent_denial_and_combined(case, isolated):
    ids = documents(case)
    assert kb(case, role="patient", kb_doc_ids=None).json()["citations"]
    for selected in ([], [ids["clinical_staff"]], [str(uuid4())]):
        result = kb(case, role="patient", kb_doc_ids=selected).json()
        assert result["guardrail"]["code"] == "KB_NO_RESULTS" and not result["citations"]
    assert "SECRET" not in kb(case, kb_doc_ids=[ids["public"]]).text
    result = ask(case, "随访", query_mode="combined", kb_doc_ids=[str(uuid4())]).json()
    assert result["citations"] and all(c["source_type"] != "kb_chunk" for c in result["citations"])


def test_validation(case, isolated):
    client, headers, *_ = case
    for selected in (["invalid"], [str(uuid4())] * 21):
        assert kb(case, kb_doc_ids=selected).status_code == 422
        assert client.post("/v1/kb/search", headers=headers["patient"],
                           json=dict(query="随访", kb_doc_ids=selected)).status_code == 422


def test_cache_partitions(case, isolated):
    from app.breast_agent.cache import kb_key
    from app.breast_kb import retriever, store

    args = ("path", ["public"], "v", "kb", "随访", 5, "enhanced")
    assert len({kb_key(*args, f, m) for f in (None, (), ("a",)) for m in (None, "m")}) == 6
    assert kb_key(*args, ("b", "a", "b")) == kb_key(*args, ("a", "b"))
    assert store.all_chunks(["public"], ()) == store.corpus_snapshot(["public"], ())[1] == []
    retriever.clear_index_cache()
    assert kb(case).json()["citations"]
    assert kb(case, kb_doc_ids=[documents(case)["public"]]).json()["citations"]
    assert retriever.index_cache_stats()["size"] == 2
    assert kb(case, question="交接").json()["citations"]
    assert retriever.index_cache_stats()["hits"] == 1
