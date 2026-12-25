"""Tests for the features added in the final build: local model adapter, video, extra sandbox limits."""
import shutil

import httpx
import pytest

from app.llm.base import LLMError
from app.llm.factory import build_adapter
from app.llm.ollama import OllamaAdapter
from app.render.sandbox import SandboxError, check_code, run_chart_code, run_video_code
from app.skill import SKILL_COMPACT, SKILL_PROMPT, skill_for
from conftest import make_settings, register_and_login

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is not installed")

VIDEO_CODE = """
from PIL import Image, ImageDraw
DURATION = 1
FPS = 6
def make_frame(t):
    img = Image.new("RGB", (160, 90), "white")
    d = ImageDraw.Draw(img)
    d.ellipse([10 + t * 80, 20, 40 + t * 80, 50], fill="red")
    return img
"""
GOOD_VIDEO_REPLY = f'<visual type="video">{VIDEO_CODE}</visual>'


# ---- Ollama adapter (no real server: httpx mock transport) ----
def adapter_with(handler) -> OllamaAdapter:
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return OllamaAdapter("http://127.0.0.1:11434", "llama3.2:3b", client=client)


def test_ollama_sends_system_prompt_and_history_and_returns_text():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["body"] = request.read().decode()
        return httpx.Response(200, json={"message": {"role": "assistant", "content": "  hello  "}})

    out = adapter_with(handler).generate([{"role": "user", "content": "hi"}], "SYSTEM TEXT")
    assert out == "hello"
    assert seen["url"] == "http://127.0.0.1:11434/api/chat"
    assert "SYSTEM TEXT" in seen["body"] and '"stream":false' in seen["body"].replace(" ", "")


@pytest.mark.parametrize("handler, message", [
    (lambda r: (_ for _ in ()).throw(httpx.ConnectError("refused")), "Ollama is not running"),
    (lambda r: (_ for _ in ()).throw(httpx.ReadTimeout("slow")), "took too long"),
    (lambda r: httpx.Response(404, json={"error": "model not found"}), "ollama pull llama3.2:3b"),
    (lambda r: httpx.Response(500, text="boom"), "returned an error"),
    (lambda r: httpx.Response(200, text="not json"), "could not be read"),
    (lambda r: httpx.Response(200, json={"message": {"content": "   "}}), "empty reply"),
])
def test_ollama_errors_are_readable(handler, message):
    with pytest.raises(LLMError, match=message):
        adapter_with(handler).generate([{"role": "user", "content": "x"}], "s")


def test_ollama_only_talks_to_the_configured_address():
    urls = []

    def handler(request):
        urls.append(request.url.host)
        return httpx.Response(200, json={"message": {"content": "ok"}})

    adapter_with(handler).generate([{"role": "user", "content": "x"}], "s")
    assert urls == ["127.0.0.1"]


def test_factory_builds_ollama_without_any_api_key(tmp_path):
    adapter = build_adapter(make_settings(tmp_path, llm_provider="ollama", gemini_api_key=""))
    assert isinstance(adapter, OllamaAdapter)


def test_small_models_get_the_compact_prompt():
    assert skill_for("ollama") is SKILL_COMPACT and skill_for("gemini") is SKILL_PROMPT
    assert len(SKILL_COMPACT) < len(SKILL_PROMPT) / 2


# ---- video ----
def test_check_code_accepts_video_code():
    check_code(VIDEO_CODE)


@needs_ffmpeg
def test_video_runs_and_returns_mp4():
    data = run_video_code(VIDEO_CODE, timeout=30)
    assert data[4:8] == b"ftyp" and len(data) > 500  # MP4 container signature


def test_video_without_make_frame():
    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg is not installed")
    with pytest.raises(SandboxError, match="make_frame"):
        run_video_code("DURATION = 1\nFPS = 5\n")


@needs_ffmpeg
def test_video_too_long_is_refused():
    with pytest.raises(SandboxError, match="limit is 10 seconds"):
        run_video_code(VIDEO_CODE.replace("DURATION = 1", "DURATION = 30"), timeout=20)


@needs_ffmpeg
def test_video_too_many_frames_per_second_is_refused():
    with pytest.raises(SandboxError, match="frames per second"):
        run_video_code(VIDEO_CODE.replace("FPS = 6", "FPS = 60"))


@needs_ffmpeg
def test_video_frame_size_limit():
    big = VIDEO_CODE.replace("(160, 90)", "(2000, 90)")
    with pytest.raises(SandboxError, match="frame size"):
        run_video_code(big)


@needs_ffmpeg
def test_video_wrong_return_type():
    with pytest.raises(SandboxError, match="Pillow image"):
        run_video_code("DURATION = 1\nFPS = 5\ndef make_frame(t):\n    return 5\n")


@needs_ffmpeg
def test_video_endless_loop_is_stopped():
    with pytest.raises(SandboxError, match="longer than 2 seconds"):
        run_video_code("while True:\n    pass\n", timeout=2)


def test_video_needs_ffmpeg_message(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda name: None)
    with pytest.raises(SandboxError, match="ffmpeg is not installed"):
        run_video_code(VIDEO_CODE)


# ---- extra sandbox hardening ----
@pytest.mark.parametrize("code", [
    "from PIL import Image\nImage.open('x.png')",
    "import numpy as np\nnp.load('x.npy')",
    "import numpy as np\nnp.save('x', [1])",
    "from PIL import Image\nImage.new('RGB',(5,5)).save('x.png')",
])
def test_file_reading_and_saving_calls_are_refused(code):
    with pytest.raises(SandboxError):
        check_code(code)


@pytest.mark.parametrize("target", ["C:/Windows/Temp/ptv_escape.png", "../escape.png"])
def test_chart_cannot_write_outside_its_folder(target):
    code = f'import matplotlib.pyplot as plt\nplt.plot([1,2])\nplt.savefig("{target}")'
    with pytest.raises(SandboxError, match="writing outside"):
        run_chart_code(code)


# ---- through the API ----
@needs_ffmpeg
def test_api_video_reply_is_stored_and_served(make_client):
    client, _ = make_client(replies=[GOOD_VIDEO_REPLY])
    h = register_and_login(client)
    chat = client.post("/chats", headers=h).json()["id"]
    r = client.post(f"/chats/{chat}/messages", headers=h, json={"content": "short video"}).json()
    assert r["assistant"]["visual_type"] == "video"
    served = client.get(r["assistant"]["file_url"], headers=h)
    assert served.status_code == 200 and served.headers["content-type"].startswith("video/mp4")


def test_api_bad_video_goes_back_to_the_model(make_client):
    bad = '<visual type="video">def make_frame(t):\n    import os\n</visual>'
    client, llm = make_client(replies=[bad])
    h = register_and_login(client)
    chat = client.post("/chats", headers=h).json()["id"]
    r = client.post(f"/chats/{chat}/messages", headers=h, json={"content": "video"}).json()
    assert len(llm.calls) == 3 and "not allowed" in r["assistant"]["text"]


# ---- prompt modes (output kind and platform shape) ----
from app.modes import request_hint  # noqa: E402


def test_default_choices_add_nothing():
    assert request_hint() == "" and request_hint("auto", "free") == ""


def test_each_mode_names_its_output_type():
    assert "type svg" in request_hint("image") and "type chart" in request_hint("chart")
    assert "animate" in request_hint("animation") and "type video" in request_hint("video")


def test_each_format_gives_sizes():
    assert "360 by 640" in request_hint("auto", "vertical")
    assert "viewBox 0 0 500 500" in request_hint("auto", "square")
    assert "640 by 360" in request_hint("video", "landscape")


def test_mode_and_format_reach_the_model_but_are_not_stored(make_client):
    client, llm = make_client()
    h = register_and_login(client)
    chat = client.post("/chats", headers=h).json()["id"]
    r = client.post(f"/chats/{chat}/messages", headers=h, json={"content": "a coffee cup", "mode": "image", "format": "vertical"}).json()
    sent = llm.calls[-1][-1]["content"]
    assert sent.startswith("a coffee cup") and "Make a still image" in sent and "9:16" in sent
    assert r["user"]["text"] == "a coffee cup"  # the stored message is what the user typed
    stored = client.get(f"/chats/{chat}/messages", headers=h).json()
    assert stored[0]["text"] == "a coffee cup"


def test_without_choices_the_model_gets_the_plain_prompt(make_client):
    client, llm = make_client()
    h = register_and_login(client)
    chat = client.post("/chats", headers=h).json()["id"]
    client.post(f"/chats/{chat}/messages", headers=h, json={"content": "a coffee cup"})
    assert llm.calls[-1][-1]["content"] == "a coffee cup"


def test_unknown_mode_or_format_is_refused(make_client):
    client, _ = make_client()
    h = register_and_login(client)
    chat = client.post("/chats", headers=h).json()["id"]
    assert client.post(f"/chats/{chat}/messages", headers=h, json={"content": "x", "mode": "hack"}).status_code == 422
    assert client.post(f"/chats/{chat}/messages", headers=h, json={"content": "x", "format": "huge"}).status_code == 422
