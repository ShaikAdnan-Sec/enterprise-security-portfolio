from fastapi.testclient import TestClient

from app import create_app, default_sim

NUMBER = "+60012345678"


def send(client, body="hello", key="k"):
    return client.post("/v1/messages", json={"to": NUMBER, "body": body}, headers={"X-Api-Key": key})


def test_messages_reach_the_sim_that_holds_the_number():
    client = TestClient(create_app(api_key="k"))
    assert send(client).status_code == 200
    messages = client.get(f"/v1/sims/{default_sim(NUMBER)}/messages").json()["messages"]
    assert [m["body"] for m in messages] == ["hello"]


def test_after_a_sim_swap_new_messages_go_to_the_new_sim_only():
    client = TestClient(create_app(api_key="k"))
    send(client, "before")
    swap = client.put(f"/v1/numbers/{NUMBER}/sim", json={"sim_id": "sim-attacker", "reason": "lost phone"})
    assert swap.json()["previous_sim"] == default_sim(NUMBER)
    send(client, "after")
    assert [m["body"] for m in client.get(f"/v1/sims/{default_sim(NUMBER)}/messages").json()["messages"]] == ["before"]
    assert [m["body"] for m in client.get("/v1/sims/sim-attacker/messages").json()["messages"]] == ["after"]
    assert client.get(f"/v1/numbers/{NUMBER}").json()["changes"][0]["reason"] == "lost phone"


def test_wrong_api_key_is_refused():
    client = TestClient(create_app(api_key="k"))
    assert send(client, key="nope").status_code == 401
