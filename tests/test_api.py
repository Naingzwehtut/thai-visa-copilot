import pytest
from fastapi.testclient import TestClient

from visa_copilot.agent import VisaCopilot
from visa_copilot.api import SessionStore, create_app
from visa_copilot.config import Settings

from .fakes import FakeClient, response, text, tool_use


@pytest.fixture
def client_and_fake(kb, catalog):
    fake = FakeClient(
        [
            response([tool_use("t1", "search_knowledge_base", {"query": "DTV"})], "tool_use"),
            response([text("Try the DTV [1].")], "end_turn"),
            response([text("Follow-up answer")], "end_turn"),
        ]
    )
    agent = VisaCopilot(client=fake, settings=Settings(), kb=kb, catalog=catalog)
    return TestClient(create_app(agent=agent)), fake


def test_health(client_and_fake):
    client, _ = client_and_fake
    assert client.get("/api/health").json()["status"] == "ok"


def test_visas_endpoint(client_and_fake):
    client, _ = client_and_fake
    body = client.get("/api/visas").json()
    assert {v["id"] for v in body["visas"]} >= {"dtv", "ltr", "retirement"}
    assert body["disclaimer"]


def test_eligibility_endpoint(client_and_fake):
    client, _ = client_and_fake
    r = client.post(
        "/api/eligibility", json={"purpose": "retirement", "age": 60, "savings_thb": 9e5}
    )
    assert r.status_code == 200
    assert r.json()["matches"][0]["visa_id"] == "retirement"


def test_eligibility_rejects_bad_input(client_and_fake):
    client, _ = client_and_fake
    assert client.post("/api/eligibility", json={"purpose": "nope"}).status_code == 422


def test_chat_returns_reply_sources_and_trace(client_and_fake):
    client, _ = client_and_fake
    body = client.post("/api/chat", json={"message": "Which visa for remote work?"}).json()
    assert body["reply"] == "Try the DTV [1]."
    assert body["sources"]
    assert body["tool_calls"][0]["name"] == "search_knowledge_base"
    assert body["usage"]["input_tokens"] == 200


def test_chat_session_keeps_history(client_and_fake):
    client, fake = client_and_fake
    first = client.post("/api/chat", json={"message": "hi"}).json()
    client.post("/api/chat", json={"message": "and then?", "session_id": first["session_id"]})
    assert (
        len(fake.calls[-1]["messages"]) == 5
    )  # user, assistant(tool), tool result, assistant, user


def test_chat_validates_message(client_and_fake):
    client, _ = client_and_fake
    assert client.post("/api/chat", json={"message": ""}).status_code == 422


def test_index_served(client_and_fake):
    client, _ = client_and_fake
    r = client.get("/")
    assert r.status_code == 200 and "Thai Visa Copilot" in r.text


def test_session_store_evicts_oldest():
    store = SessionStore(max_sessions=2)
    a, _ = store.get_or_create(None)
    store.get_or_create(None)
    store.get_or_create(None)
    assert len(store) == 2
    new_id, _ = store.get_or_create(a)
    assert new_id != a


def test_chat_without_credentials_returns_503(kb, catalog):
    class NoCredsClient(FakeClient):
        def _create(self, **kwargs):
            raise TypeError('"Could not resolve authentication method. Expected one of api_key"')

    agent = VisaCopilot(client=NoCredsClient([]), settings=Settings(), kb=kb, catalog=catalog)
    r = TestClient(create_app(agent=agent)).post("/api/chat", json={"message": "hi"})
    assert r.status_code == 503
    assert "not configured" in r.json()["detail"]
