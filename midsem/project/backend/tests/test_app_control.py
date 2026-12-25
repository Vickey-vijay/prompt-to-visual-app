"""Tests for stopping with the run window and for the no-store home page."""
import os

from fastapi.testclient import TestClient

from app import window_watch
from app.main import create_app
from conftest import FakeLLM, GOOD_SVG, make_settings


def test_finds_the_cmd_window_above_the_server():
    table = {10: (1, "explorer.exe"), 20: (10, "cmd.exe"), 30: (20, "python.exe"), 40: (30, "python.exe")}
    assert window_watch.find_window_process(40, table) == 20


def test_finds_nothing_when_no_cmd_window_is_above():
    table = {10: (1, "explorer.exe"), 30: (10, "python.exe"), 40: (30, "python.exe")}
    assert window_watch.find_window_process(40, table) is None


def test_a_loop_in_the_process_table_does_not_hang():
    table = {1: (2, "python.exe"), 2: (1, "python.exe")}
    assert window_watch.find_window_process(1, table) is None


def test_the_watcher_does_nothing_unless_run_bat_asks(monkeypatch):
    started = []
    monkeypatch.delenv("STOP_WITH_WINDOW", raising=False)
    monkeypatch.setattr(window_watch.threading, "Thread", lambda *a, **k: started.append(1))
    window_watch.start_if_enabled()
    assert started == []


def test_the_real_process_table_contains_this_process():
    if os.name != "nt":
        return
    assert os.getpid() in window_watch._processes()


def test_home_page_is_never_cached(tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html><body>app</body></html>", encoding="utf-8")
    app = create_app(make_settings(tmp_path, frontend_dist=dist), llm=FakeLLM([GOOD_SVG]))
    response = TestClient(app).get("/")
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    head = TestClient(app).head("/")
    assert head.status_code == 200 and head.headers["cache-control"] == "no-store"
