import pytest
from fastapi.testclient import TestClient

TOKEN = "test-only-" + "r"*24

@pytest.fixture(autouse=True)
def identities(monkeypatch):
    import json
    monkeypatch.setenv("TRIAGE_USERS", json.dumps({"sam":{"role":"admin","token":TOKEN},
                                                 "reader":{"role":"viewer","token":"v"*24}}))


class ReviewClient(TestClient):
    def post(self, url, **kwargs):
        if url.endswith("/decision"):
            payload = kwargs["json"]
            payload.setdefault("review_id", self.get(url.rsplit("/", 1)[0]).json().get("review_id"))
        return super().post(url, **kwargs)


from src.api.main import create_app
from tests.fakes import ScriptedLLM, answer, decline_answer, make_tools


def make_client(tmp_path, llm=None):
    tools, tickets, _ = make_tools()
    app = create_app(llm=llm or ScriptedLLM(answer()), rewrite=lambda text: "",
                     db_path=tmp_path / "checkpoints.sqlite", tools=tools)
    return ReviewClient(app, headers={"Authorization":"Bearer "+TOKEN}, raise_server_exceptions=False), tickets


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
                           json={"approved": True, "reason": "exit 137", "runbook": "oom_killed_container"}).json()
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

def test_roles_expiry_and_stale_revision(tmp_path, monkeypatch):
    client, tickets = make_client(tmp_path)
    path = "/incidents/INC-001"
    with client:
        assert client.get(path, headers={"authorization":""}).status_code == 401
        assert client.post(path+"/investigate", headers={"authorization":"Bearer "+"v"*24}).status_code == 403
        first = client.post(path+"/investigate").json()
        assert first["analysis"]["citations"] == [2]
        assert client.post(path+"/decision", json={"approved":"true"}).status_code == 422
        assert client.post(path+"/decision", json={"approved":True,"review_id":"old"}).status_code == 409
        assert client.post(path+"/decision", json={"approved":True,"review_id":None}).status_code == 409
        monkeypatch.setenv("REVIEW_SECONDS","-1")
        assert client.post(path+"/decision", json={"approved":True}).status_code == 409
        assert not tickets


def test_simultaneous_approval(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    client, tickets = make_client(tmp_path)
    path = "/incidents/INC-001"
    with client, ThreadPoolExecutor(2) as pool:
        revision = client.post(path+"/investigate").json()["review_id"]
        def approve(_):
            return client.post(path+"/decision", json={"approved":True,"review_id":revision}).status_code
        assert sorted(pool.map(approve, range(2))) == [200,409]
        assert len(tickets) == 1
        assert client.get(path).json()["review"]["actor"] == "sam"
        assert client.post("/maintenance/prune").json() == {"deleted":[]}


def test_model_error_is_redacted(tmp_path):
    class Broken:
        async def ainvoke(self, prompt):
            raise RuntimeError("private-string")
    client, tickets = make_client(tmp_path, Broken())
    with client:
        result = client.post("/incidents/INC-001/investigate")
        assert result.status_code == 502 and "private-string" not in result.text
        assert client.get("/incidents/INC-001").json()["status"] == "new"
        assert not tickets


def test_streamlit_review(tmp_path, monkeypatch):
    import httpx
    from streamlit.testing.v1 import AppTest
    client, tickets = make_client(tmp_path)
    with client:
        client.post("/incidents/INC-001/investigate")
        def api(method, url, **kwargs):
            return client.request(method, httpx.URL(url).path, headers=kwargs["headers"], json=kwargs.get("json"))
        monkeypatch.setattr(httpx, "request", api)
        app = AppTest.from_file("../src/ui/app.py", default_timeout=20).run()
        app.text_input(key="api_token").set_value(TOKEN).run()
        assert not app.exception and app.text_area
        assert not tickets


def test_concurrent_investigations(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    model = ScriptedLLM(answer())
    client, _ = make_client(tmp_path, model)
    with client, ThreadPoolExecutor(2) as pool:
        def start(_):
            return client.post("/incidents/INC-001/investigate").json()["review_id"]
        assert len(set(pool.map(start, range(2)))) == 1
        assert model.calls == 1


def test_duplicate_local_writes(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from src.mcp_servers import tickets_server as ts
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(ts, "TICKET_FILE", tmp_path/"tickets.json")
    with ThreadPoolExecutor(4) as pool:
        def file(_):
            return ts.create_ticket("INC-001","Review incident","Investigate this incident","P2")["ticket_id"]
        assert len(set(pool.map(file, range(4)))) == 1
        assert len(ts._read_tickets()) == 1
