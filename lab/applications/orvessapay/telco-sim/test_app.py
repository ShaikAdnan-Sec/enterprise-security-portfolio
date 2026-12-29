import pytest
from fastapi.testclient import TestClient

from app import create_app, default_sim

NUMBER = "+60012345678"


def send(client, body="hello", key="k"):
    return client.post("/v1/messages", json={"to": NUMBER, "body": body}, headers={"X-Api-Key": key})


def test_messages_reach_the_sim_that_holds_the_number():
    client = TestClient(create_app(api_key="k", lookup_key="l"))
    assert send(client).status_code == 200
    messages = client.get(f"/v1/sims/{default_sim(NUMBER)}/messages").json()["messages"]
    assert [m["body"] for m in messages] == ["hello"]


def test_after_a_sim_swap_new_messages_go_to_the_new_sim_only():
    client = TestClient(create_app(api_key="k", lookup_key="l"))
    send(client, "before")
    swap = client.put(f"/v1/numbers/{NUMBER}/sim", json={"sim_id": "sim-attacker", "reason": "lost phone"})
    assert swap.json()["previous_sim"] == default_sim(NUMBER)
    send(client, "after")
    assert [m["body"] for m in client.get(f"/v1/sims/{default_sim(NUMBER)}/messages").json()["messages"]] == ["before"]
    assert [m["body"] for m in client.get("/v1/sims/sim-attacker/messages").json()["messages"]] == ["after"]
    assert client.get(f"/v1/numbers/{NUMBER}").json()["changes"][0]["reason"] == "lost phone"


def test_wrong_api_key_is_refused():
    client = TestClient(create_app(api_key="k", lookup_key="l"))
    assert send(client, key="nope").status_code == 401


def test_the_lookup_reports_when_the_number_last_moved_to_another_sim():
    client = TestClient(create_app(api_key="k", lookup_key="l"))
    assert client.get(f"/v1/lookup/{NUMBER}", headers={"X-Api-Key": "l"}).json()["sim_changed_at"] is None
    client.put(f"/v1/numbers/{NUMBER}/sim", json={"sim_id": "sim-new"})
    found = client.get(f"/v1/lookup/{NUMBER}", headers={"X-Api-Key": "l"}).json()
    assert found["line_type"] == "mobile" and found["sim_changed_at"] is not None


def test_the_lookup_key_and_the_messaging_key_open_only_their_own_api():
    client = TestClient(create_app(api_key="k", lookup_key="l"))
    assert client.get(f"/v1/lookup/{NUMBER}", headers={"X-Api-Key": "k"}).status_code == 401
    assert send(client, key="l").status_code == 401
    assert client.get("/v1/lookup/12345", headers={"X-Api-Key": "l"}).status_code == 422


@pytest.mark.parametrize("keys", [("", "l"), ("k", "")])
def test_the_simulator_refuses_to_start_without_both_keys(keys):
    with pytest.raises(RuntimeError):
        create_app(api_key=keys[0], lookup_key=keys[1])
