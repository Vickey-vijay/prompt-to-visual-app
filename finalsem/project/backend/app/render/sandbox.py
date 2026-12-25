"""Run untrusted model-written Python in a separate process with limits.

Layers of protection (in order):
1. An AST check refuses disallowed imports, dunder names, file-reading and file-writing calls and dangerous built-ins.
2. The code runs in a separate interpreter process, in a fresh temporary folder, with a stripped environment.
3. A watchdog kills the process after a time limit or when its memory passes a limit.
4. Inside the process, imports written by the code are checked again, sockets are switched off, and any file
   write outside the temporary folder is refused.
These are practical limits for a single-user demo, not a hardened security boundary.

Two kinds of run: a chart (matplotlib code that saves output.png) and a video (code that defines make_frame(t);
the frames are drawn inside the sandbox and encoded to MP4 by ffmpeg outside it).
"""
import ast
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import psutil

log = logging.getLogger("app.render.sandbox")
RUNNER = Path(__file__).with_name("sandbox_runner.py")

ALLOWED_IMPORTS = {
    "matplotlib", "numpy", "PIL", "math", "random", "datetime", "collections", "itertools",
    "statistics", "json", "colorsys", "functools", "string", "textwrap", "decimal", "fractions",
}
BANNED_NAMES = {
    "eval", "exec", "compile", "open", "input", "breakpoint", "globals", "locals", "vars",
    "getattr", "setattr", "delattr", "memoryview", "exit", "quit",
    # reading and writing files through libraries
    "save", "load", "loadtxt", "savetxt", "genfromtxt", "savez", "savez_compressed", "fromfile", "tofile", "memmap",
}


class SandboxError(Exception):
    """Rendering failed. The message is safe to show the user and to feed back to the model."""


def check_code(code: str) -> None:
    """Static checks. Raises SandboxError with a clear reason."""
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        raise SandboxError(f"Python syntax error on line {exc.lineno}: {exc.msg}") from exc
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] not in ALLOWED_IMPORTS:
                    raise SandboxError(f"The import '{alias.name}' is not allowed. Allowed: {', '.join(sorted(ALLOWED_IMPORTS))}.")
        elif isinstance(node, ast.ImportFrom):
            if node.level or (node.module or "").split(".")[0] not in ALLOWED_IMPORTS:
                raise SandboxError(f"The import from '{node.module}' is not allowed. Allowed: {', '.join(sorted(ALLOWED_IMPORTS))}.")
        elif isinstance(node, ast.Name) and (node.id in BANNED_NAMES or (node.id.startswith("__") and node.id.endswith("__"))):
            raise SandboxError(f"The name '{node.id}' is not allowed in this sandbox.")
        elif isinstance(node, ast.Attribute) and (node.attr.startswith("__") or node.attr in BANNED_NAMES):
            raise SandboxError(f"The attribute '{node.attr}' is not allowed in this sandbox.")


def _tree_rss_mb(proc: psutil.Process) -> float:
    try:
        total = proc.memory_info().rss
        for child in proc.children(recursive=True):
            total += child.memory_info().rss
        return total / (1024 * 1024)
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return 0.0


def _kill_tree(proc: psutil.Process) -> None:
    try:
        for child in proc.children(recursive=True):
            child.kill()
        proc.kill()
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        pass


def _execute(work: Path, code: str, mode: str, timeout: int, memory_mb: int, video_max_seconds: int) -> None:
    """Run code in the child process inside `work`. Raises SandboxError on any failure."""
    (work / "code.py").write_text(code, encoding="utf-8")
    env = {
        "PATH": os.environ.get("PATH", ""),
        "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
        "TEMP": str(work),
        "TMP": str(work),
        "MPLCONFIGDIR": str(work / "mpl"),
        "MPLBACKEND": "Agg",
        "PYTHONDONTWRITEBYTECODE": "1",
        "VIDEO_MAX_SECONDS": str(video_max_seconds),
    }
    err_file = work / "stderr.txt"
    with open(work / "stdout.txt", "wb") as out, open(err_file, "wb") as err:
        popen = subprocess.Popen(
            [sys.executable, "-I", str(RUNNER), "code.py", mode], cwd=work, env=env, stdout=out, stderr=err,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        proc = psutil.Process(popen.pid)
        started = time.monotonic()
        reason = ""
        while popen.poll() is None:
            if time.monotonic() - started > timeout:
                reason = f"The code took longer than {timeout} seconds and was stopped."
            elif _tree_rss_mb(proc) > memory_mb:
                reason = f"The code used more than {memory_mb} MB of memory and was stopped."
            if reason:
                _kill_tree(proc)
                popen.wait()
                break
            time.sleep(0.05)
    if reason:
        raise SandboxError(reason)
    if popen.returncode != 0:
        tail = err_file.read_text(encoding="utf-8", errors="replace").strip().splitlines()[-6:]
        log.info("sandbox code failed: %s", " | ".join(tail))
        raise SandboxError("The Python code failed: " + (" ".join(tail) or f"exit code {popen.returncode}"))


def run_chart_code(code: str, timeout: int = 20, memory_mb: int = 512) -> bytes:
    """Run matplotlib code and return the PNG bytes it produced."""
    check_code(code)
    with tempfile.TemporaryDirectory(prefix="ptv_") as tmp:
        work = Path(tmp)
        _execute(work, code, "chart", timeout, memory_mb, 10)
        png = work / "output.png"
        if not png.exists():
            raise SandboxError('The code ran but did not save a picture. Call plt.savefig("output.png") at the end.')
        return png.read_bytes()


def run_video_code(code: str, timeout: int = 20, memory_mb: int = 512, max_seconds: int = 10, ffmpeg_timeout: int = 60) -> bytes:
    """Run frame-drawing code in the sandbox, then encode the frames to MP4 with ffmpeg. Returns the MP4 bytes."""
    check_code(code)
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise SandboxError("ffmpeg is not installed on this computer, so videos cannot be made. Install ffmpeg and add it to PATH.")
    with tempfile.TemporaryDirectory(prefix="ptv_") as tmp:
        work = Path(tmp)
        _execute(work, code, "video", timeout, memory_mb, max_seconds)
        meta_file = work / "meta.json"
        if not meta_file.exists():
            raise SandboxError("The video code ran but produced no frames.")
        meta = json.loads(meta_file.read_text(encoding="utf-8"))
        command = [
            ffmpeg, "-y", "-loglevel", "error", "-framerate", str(meta["fps"]), "-i", "frame_%04d.png",
            "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2,format=yuv420p", "-c:v", "libx264", "-movflags", "+faststart", "out.mp4",
        ]
        try:
            result = subprocess.run(command, cwd=work, capture_output=True, text=True, timeout=ffmpeg_timeout,
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except subprocess.TimeoutExpired as exc:
            raise SandboxError(f"Encoding the video took longer than {ffmpeg_timeout} seconds.") from exc
        out = work / "out.mp4"
        if result.returncode != 0 or not out.exists():
            log.error("ffmpeg failed: %s", result.stderr[-400:])
            raise SandboxError("The frames could not be turned into a video.")
        return out.read_bytes()
