"""API tests with a scripted fake model (no network, no quota)."""
from conftest import GOOD_CHART, GOOD_SVG, LLMError, register_and_login


def new_chat(client, headers):
    r = client.post("/chats", headers=headers)
    assert r.status_code == 201
    return r.json()["id"]


# ---- auth ----
def test_register_login_me(make_client):
    client, _ = make_client()
    headers = register_and_login(client)
    assert client.get("/auth/me", headers=headers).json()["email"] == "a@example.com"


def test_register_rules(make_client):
    client, _ = make_client()
    assert client.post("/auth/register", json={"email": "bad", "password": "password123"}).status_code == 422
    assert client.post("/auth/register", json={"email": "a@example.com", "password": "short"}).status_code == 422
    assert client.post("/auth/register", json={"email": "a@example.com", "password": "password123"}).status_code == 201
    assert client.post("/auth/register", json={"email": "A@Example.com", "password": "password123"}).status_code == 409


def test_login_wrong_password(make_client):
    client, _ = make_client()
    register_and_login(client)
    r = client.post("/auth/login", json={"email": "a@example.com", "password": "nope-nope"})
    assert r.status_code == 401


def test_protected_routes_need_token(make_client):
    client, _ = make_client()
    assert client.get("/chats").status_code == 401
    assert client.get("/chats", headers={"Authorization": "Bearer garbage"}).status_code == 401


# ---- chats ----
def test_chats_listed_newest_first_and_title_from_first_prompt(auth_client):
    client, h, _ = auth_client
    first, second = new_chat(client, h), new_chat(client, h)
    client.post(f"/chats/{first}/messages", headers=h, json={"content": "draw a circle " + "x" * 60})
    titles = client.get("/chats", headers=h).json()
    assert [c["id"] for c in titles] == [first, second]  # first was updated most recently
    assert titles[0]["title"] == ("draw a circle " + "x" * 60)[:40]


def test_rename_delete_and_isolation(make_client):
    client, _ = make_client()
    h1 = register_and_login(client, "one@example.com")
    h2 = register_and_login(client, "two@example.com")
    chat = new_chat(client, h1)
    assert client.patch(f"/chats/{chat}", headers=h1, json={"title": "Mine"}).json()["title"] == "Mine"
    assert client.get(f"/chats/{chat}/messages", headers=h2).status_code == 404
    assert client.patch(f"/chats/{chat}", headers=h2, json={"title": "Hack"}).status_code == 404
    assert client.delete(f"/chats/{chat}", headers=h2).status_code == 404
    assert client.delete(f"/chats/{chat}", headers=h1).status_code == 204
    assert client.get("/chats", headers=h1).json() == []


# ---- messages and generation ----
def test_send_message_svg(auth_client):
    client, h, _ = auth_client
    chat = new_chat(client, h)
    r = client.post(f"/chats/{chat}/messages", headers=h, json={"content": "red circle"}).json()
    assert r["assistant"]["visual_type"] == "svg"
    assert r["assistant"]["text"] == "Here you go."  # the code is not shown as text
    file_r = client.get(r["assistant"]["file_url"], headers=h)
    assert file_r.status_code == 200 and b"<circle" in file_r.content
    assert file_r.headers["content-type"].startswith("image/svg+xml")
    history = client.get(f"/chats/{chat}/messages", headers=h).json()
    assert [m["role"] for m in history] == ["user", "assistant"]


def test_send_message_chart(make_client):
    client, _ = make_client(replies=[GOOD_CHART])
    h = register_and_login(client)
    chat = new_chat(client, h)
    r = client.post(f"/chats/{chat}/messages", headers=h, json={"content": "bar chart"}).json()
    assert r["assistant"]["visual_type"] == "chart"
    png = client.get(r["assistant"]["file_url"], headers=h).content
    assert png.startswith(b"\x89PNG")


def test_retry_loop_recovers_after_bad_code(make_client):
    bad = '<visual type="svg"><svg><rect></svg></visual>'
    client, llm = make_client(replies=[bad, GOOD_SVG])
    h = register_and_login(client)
    chat = new_chat(client, h)
    r = client.post(f"/chats/{chat}/messages", headers=h, json={"content": "x"}).json()
    assert r["assistant"]["visual_type"] == "svg"
    assert len(llm.calls) == 2
    feedback = llm.calls[1][-1]["content"]
    assert "Rendering failed" in feedback and "not valid XML" in feedback  # the error went back to the model


def test_retry_loop_stops_after_two_retries(make_client):
    bad = '<visual type="svg"><svg><rect></svg></visual>'
    client, llm = make_client(replies=[bad])
    h = register_and_login(client)
    chat = new_chat(client, h)
    r = client.post(f"/chats/{chat}/messages", headers=h, json={"content": "x"}).json()
    assert len(llm.calls) == 3  # one try plus two retries
    assert r["assistant"]["visual_type"] is None and "could not draw" in r["assistant"]["text"]


def test_reply_without_tag_is_retried_then_reported(make_client):
    client, llm = make_client(replies=["I cannot help with that."])
    h = register_and_login(client)
    chat = new_chat(client, h)
    r = client.post(f"/chats/{chat}/messages", headers=h, json={"content": "x"}).json()
    assert len(llm.calls) == 3 and "no <visual" in r["assistant"]["text"]


def test_provider_error_becomes_readable_message_and_is_saved(make_client):
    client, llm = make_client(replies=[LLMError("The Gemini free tier is busy.")])
    h = register_and_login(client)
    chat = new_chat(client, h)
    r = client.post(f"/chats/{chat}/messages", headers=h, json={"content": "x"})
    assert r.status_code == 200
    assert "free tier is busy" in r.json()["assistant"]["text"]
    assert len(llm.calls) == 1  # provider errors are not retried
    assert len(client.get(f"/chats/{chat}/messages", headers=h).json()) == 2


def test_unexpected_crash_does_not_break_request(make_client):
    client, _ = make_client(replies=[RuntimeError("boom")])
    h = register_and_login(client)
    chat = new_chat(client, h)
    r = client.post(f"/chats/{chat}/messages", headers=h, json={"content": "x"})
    assert r.status_code == 200 and "went wrong" in r.json()["assistant"]["text"]


def test_history_is_sent_to_the_model(auth_client):
    client, h, llm = auth_client
    chat = new_chat(client, h)
    client.post(f"/chats/{chat}/messages", headers=h, json={"content": "first"})
    client.post(f"/chats/{chat}/messages", headers=h, json={"content": "make it blue"})
    roles = [m["role"] for m in llm.calls[-1]]
    assert roles == ["user", "assistant", "user"] and llm.calls[-1][-1]["content"] == "make it blue"


def test_rate_limit_per_user(make_client):
    client, _ = make_client(prompts_per_hour=2)
    h = register_and_login(client)
    chat = new_chat(client, h)
    for _ in range(2):
        assert client.post(f"/chats/{chat}/messages", headers=h, json={"content": "x"}).status_code == 200
    r = client.post(f"/chats/{chat}/messages", headers=h, json={"content": "x"})
    assert r.status_code == 429 and "prompts per hour" in r.json()["detail"]
    other = register_and_login(client, "other@example.com")  # another user is not affected
    assert client.post(f"/chats/{new_chat(client, other)}/messages", headers=other, json={"content": "x"}).status_code == 200


def test_empty_prompt_rejected(auth_client):
    client, h, _ = auth_client
    chat = new_chat(client, h)
    assert client.post(f"/chats/{chat}/messages", headers=h, json={"content": ""}).status_code == 422
    assert client.post(f"/chats/{chat}/messages", headers=h, json={"content": "   "}).status_code == 422


# ---- files ----
def test_files_are_owner_only(make_client):
    client, _ = make_client()
    h1 = register_and_login(client, "one@example.com")
    h2 = register_and_login(client, "two@example.com")
    chat = new_chat(client, h1)
    url = client.post(f"/chats/{chat}/messages", headers=h1, json={"content": "x"}).json()["assistant"]["file_url"]
    assert client.get(url, headers=h1).status_code == 200
    assert client.get(url, headers=h2).status_code == 404
    assert client.get(url).status_code == 401
    assert client.get("/files/1/..%2Fapp.db", headers=h1).status_code == 404


def test_delete_chat_removes_files(make_client, tmp_path):
    client, _ = make_client()
    h = register_and_login(client)
    chat = new_chat(client, h)
    url = client.post(f"/chats/{chat}/messages", headers=h, json={"content": "x"}).json()["assistant"]["file_url"]
    assert client.delete(f"/chats/{chat}", headers=h).status_code == 204
    assert client.get(url, headers=h).status_code == 404


def test_provider_switch_by_config(tmp_path):
    from app.config import Settings  # noqa: F401
    from app.llm.base import LLMError as E
    from app.llm.factory import build_adapter
    from conftest import make_settings
    import pytest

    with pytest.raises(E, match="Unknown LLM_PROVIDER"):
        build_adapter(make_settings(tmp_path, llm_provider="nope"))
    with pytest.raises(E, match="No Gemini API key"):
        build_adapter(make_settings(tmp_path, gemini_api_key=""))
