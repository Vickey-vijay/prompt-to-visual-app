r"""Offline check: run the app on the local model with every internet setting removed and watch its network use.

What it does:
  1. Starts the app with LLM_PROVIDER=ollama, no Gemini key, and proxy settings pointing at a dead address.
  2. Registers a user and sends three prompts (picture, chart, video) through the API.
  3. While they run, lists the network connections of the app process every 50 ms.
  4. Passes only if every connection seen is to this computer (127.0.0.1 or ::1) and all three prompts gave a file.
Limit: this shows what the app process itself connected to during the run. It does not switch the network adapter off.
Usage (from backend/):  .venv\Scripts\python eval\offline_check.py
"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import httpx
import psutil

BACKEND = Path(__file__).resolve().parent.parent
PORT = 8751
PROMPTS = ["Simple flat logo of a coffee cup", "Bar chart of sales: Jan 10, Feb 14, Mar 9", "Short video of a circle that grows and shrinks"]


def main() -> int:
    data_dir = tempfile.mkdtemp(prefix="ptv_offline_")
    env = {k: v for k, v in os.environ.items() if k.lower() not in ("gemini_api", "gemini_api_key", "google_api_key")}
    env.update(LLM_PROVIDER="ollama", DATA_DIR=data_dir, JWT_SECRET="offline-check-secret-offline-check-secret",
               HTTP_PROXY="http://127.0.0.1:9", HTTPS_PROXY="http://127.0.0.1:9", ALL_PROXY="http://127.0.0.1:9")
    server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app_factory", "--factory", "--port", str(PORT)],
                              cwd=BACKEND, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    remote: set[str] = set()
    stats = {"samples": 0, "with_connections": 0, "errors": 0}
    stop = threading.Event()

    def watch() -> None:
        proc = psutil.Process(server.pid)
        while not stop.is_set():
            try:
                # on Windows the virtual-environment launcher starts the real interpreter as a child process
                found = [c for p in [proc, *proc.children(recursive=True)] for c in p.net_connections(kind="inet") if c.raddr]
                stats["samples"] += 1
                stats["with_connections"] += bool(found)
                remote.update(c.raddr.ip for c in found)
            except psutil.Error:
                stats["errors"] += 1
            time.sleep(0.05)

    watcher = threading.Thread(target=watch, daemon=True)
    watcher.start()
    results = []
    try:
        base = f"http://127.0.0.1:{PORT}"
        client = httpx.Client(base_url=base, timeout=300, trust_env=False)
        for _ in range(60):
            try:
                if client.get("/health").status_code == 200:
                    break
            except httpx.HTTPError:
                time.sleep(0.5)
        client.post("/auth/register", json={"email": "offline@example.com", "password": "offline-password"})
        token = client.post("/auth/login", json={"email": "offline@example.com", "password": "offline-password"}).json()["token"]
        headers = {"Authorization": f"Bearer {token}"}
        chat = client.post("/chats", headers=headers).json()["id"]
        for prompt in PROMPTS:
            started = time.time()
            reply = client.post(f"/chats/{chat}/messages", headers=headers, json={"content": prompt}).json()["assistant"]
            results.append({"prompt": prompt, "type": reply["visual_type"], "seconds": round(time.time() - started, 1), "ok": bool(reply["file_url"])})
    finally:
        stop.set()
        watcher.join(timeout=2)
        server.terminate()
    local_only = remote <= {"127.0.0.1", "::1"}
    summary = {"remote_addresses_seen": sorted(remote), "local_only": local_only, "samples": stats, "results": results,
               "passed": local_only and stats["with_connections"] > 0 and all(r["ok"] for r in results)}
    (Path(__file__).with_name("offline_check_result.json")).write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
