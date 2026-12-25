import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import Settings  # noqa: E402
from app.llm.base import LLMError  # noqa: E402
from app.main import create_app  # noqa: E402

GOOD_SVG = '<visual type="svg"><svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><circle cx="50" cy="50" r="40" fill="red"/></svg></visual>'
GOOD_CHART = (
    '<visual type="chart">\nimport matplotlib.pyplot as plt\nplt.bar(["a","b"],[1,2])\nplt.savefig("output.png")\n</visual>'
)


class FakeLLM:
    """Returns the scripted replies in order, then repeats the last one. Raises if a reply is an LLMError."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def generate(self, messages, system_prompt):
        self.calls.append(messages)
        item = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(item, Exception):
            raise item
        return "Here you go.\n" + item


def make_settings(tmp_path, **over) -> Settings:
    data = tmp_path / "data"
    files = data / "files"
    files.mkdir(parents=True, exist_ok=True)
    base = dict(
        llm_provider="gemini", gemini_api_key="x", gemini_model="m", jwt_secret="test-secret-test-secret-test-secret",
        jwt_hours=1, data_dir=data, files_dir=files, db_url=f"sqlite:///{(data / 't.db').as_posix()}",
        max_retries=2, prompts_per_hour=30, sandbox_timeout=20, sandbox_memory_mb=512, frontend_dist=tmp_path / "nodist",
        ollama_url="http://127.0.0.1:11434", ollama_model="llama3.2:3b", ollama_timeout=30, video_max_seconds=10, ffmpeg_timeout=60,
    )
    base.update(over)
    return Settings(**base)


@pytest.fixture
def make_client(tmp_path):
    def build(replies=(GOOD_SVG,), **over):
        llm = FakeLLM(replies)
        client = TestClient(create_app(make_settings(tmp_path, **over), llm=llm))
        return client, llm

    return build


def register_and_login(client, email="a@example.com", password="password123"):
    assert client.post("/auth/register", json={"email": email, "password": password}).status_code == 201
    token = client.post("/auth/login", json={"email": email, "password": password}).json()["token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def auth_client(make_client):
    client, llm = make_client()
    return client, register_and_login(client), llm


__all__ = ["FakeLLM", "GOOD_SVG", "GOOD_CHART", "LLMError", "register_and_login"]
