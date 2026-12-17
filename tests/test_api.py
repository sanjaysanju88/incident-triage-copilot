from fastapi.testclient import TestClient

from src.api.main import create_app
from tests.fakes import ScriptedLLM, answer, decline_answer, make_tools


def make_client(tmp_path, llm=None):
    tools, tickets, _ = make_tools()
    app = create_app(llm=llm or ScriptedLLM(answer()), rewrite=lambda text: "",
                     db_path=tmp_path / "checkpoints.sqlite", tools=tools)
    return TestClient(app, raise_server_exceptions=False), tickets


def test_lists_incidents_with_status(tmp_path):
    client, _ = make_client(tmp_path)
    with client:
        rows = client.get("/incidents").json()
        assert [r["incident_id"] for r in rows] == ["INC-001", "INC-002", "INC-003"]
        assert {r["status"] for r in rows} == {"new"}


def test_invalid_incident_id_is_rejected(tmp_path):
    client, _ = make_client(tmp_path)
    with client:
        assert client.post("/incidents/banana/investigate").status_code == 422
        assert client.get("/incidents/banana").status_code == 422


def test_investigate_pauses_for_approval_without_creating_a_ticket(tmp_path):
    client, tickets = make_client(tmp_path)
    with client:
        view = client.post("/incidents/INC-001/investigate").json()
        assert view["status"] == "awaiting_approval" and tickets == []
        assert view["analysis"]["runbook"] == "memory_leak"
        assert list(view["candidates"]) == ["memory_leak", "oom_killed_container", "high_api_latency"]
        assert view["candidates"]["memory_leak"] == ["Restart pods one at a time.", "Capture a heap dump first."]
        assert client.post("/incidents/INC-001/investigate").json()["status"] == "awaiting_approval"


def test_approve_with_another_runbook_files_that_runbook(tmp_path):
    client, tickets = make_client(tmp_path)
    with client:
        client.post("/incidents/INC-001/investigate")
        assert client.post("/incidents/INC-001/decision",
                           json={"approved": True, "runbook": "nope"}).status_code == 422
        done = client.post("/incidents/INC-001/decision",
                           json={"approved": True, "runbook": "oom_killed_container"}).json()
        assert done["outcome"] == "ticket_created" and len(tickets) == 1
        assert "reviewer chose: oom_killed_container" in tickets[0]["title"]


def test_decision_requires_a_paused_incident(tmp_path):
    client, tickets = make_client(tmp_path)
    with client:
        assert client.post("/incidents/INC-002/decision", json={"approved": True}).status_code == 409
        client.post("/incidents/INC-001/investigate")
        client.post("/incidents/INC-001/decision", json={"approved": True})
        assert client.post("/incidents/INC-001/decision", json={"approved": True}).status_code == 409
        assert len(tickets) == 1


def test_reject_creates_nothing_and_reset_allows_a_new_run(tmp_path):
    client, tickets = make_client(tmp_path)
    with client:
        client.post("/incidents/INC-002/investigate")
        assert client.post("/incidents/INC-002/decision", json={"approved": False}).json()["outcome"] == "rejected"
        assert tickets == []
        assert client.delete("/incidents/INC-002").json()["status"] == "new"
        assert client.post("/incidents/INC-002/investigate").json()["status"] == "awaiting_approval"


def test_declined_investigate_exposes_declined_flag_and_files_escalation(tmp_path):
    client, tickets = make_client(tmp_path, llm=ScriptedLLM(decline_answer()))
    with client:
        view = client.post("/incidents/INC-001/investigate").json()
        assert view["status"] == "awaiting_approval"
        assert view["analysis"]["runbook"] == "NONE"
        assert view["analysis"]["declined"] is True
        done = client.post("/incidents/INC-001/decision", json={"approved": True}).json()
        assert done["outcome"] == "ticket_created" and len(tickets) == 1
        assert "NEEDS MANUAL TRIAGE" in tickets[0]["title"]