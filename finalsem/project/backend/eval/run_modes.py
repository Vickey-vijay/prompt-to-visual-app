r"""Tries a few prompt-mode and shape choices on the configured model and checks the size of each result.

Usage (from backend/):  .venv\Scripts\python eval\run_modes.py <label>
Writes eval/results_modes_<label>.json. Not part of the unit tests.
"""
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from app.config import load_settings  # noqa: E402
from app.llm.base import LLMError  # noqa: E402
from app.llm.factory import build_adapter  # noqa: E402
from app.modes import request_hint  # noqa: E402
from app.pipeline import make_visual  # noqa: E402

CASES = [
    ("image", "vertical", "Simple flat logo of a coffee cup"),
    ("chart", "square", "Bar chart of sales: Jan 10, Feb 14, Mar 9"),
    ("animation", "landscape", "Animate a ball bouncing"),
    ("video", "vertical", "Short video of a circle that grows and shrinks"),
    ("video", "landscape", "Short video of a ball bouncing across the floor"),
    ("auto", "free", "Simple flat logo of a coffee cup"),
]


def size_of(path: Path, kind: str) -> str:
    if kind in ("svg", "html"):
        m = re.search(r'viewBox="([^"]+)"', path.read_text(encoding="utf-8"))
        return f"viewBox {m.group(1)}" if m else "no viewBox"
    if kind == "chart":
        from PIL import Image

        with Image.open(path) as im:
            return f"{im.width}x{im.height}"
    probe = shutil.which("ffprobe")
    if kind == "video" and probe:
        out = subprocess.run([probe, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0", str(path)],
                             capture_output=True, text=True).stdout.strip()
        return out.replace(",", "x")
    return "?"


def main() -> None:
    label = sys.argv[1] if len(sys.argv) > 1 else "run"
    settings = load_settings()
    llm = build_adapter(settings)
    out_dir = HERE / f"files_modes_{label}"
    rows = []
    for mode, fmt, prompt in CASES:
        content = prompt + ("\n\n" + request_hint(mode, fmt) if request_hint(mode, fmt) else "")
        started = time.time()
        row = {"mode": mode, "format": fmt, "prompt": prompt, "provider": settings.llm_provider}
        try:
            result = make_visual(llm, [{"role": "user", "content": content}], settings, out_dir)
            row.update(type=result.visual_type, attempts=result.attempts, error=result.error, file=result.file_name)
            if result.file_name:
                row["size"] = size_of(out_dir.parent / result.file_name, result.visual_type)
        except LLMError as exc:
            row.update(type=None, attempts=0, error=f"provider: {exc}", file=None)
        row["seconds"] = round(time.time() - started, 1)
        rows.append(row)
        print(f"{mode:9s} {fmt:9s} -> {row.get('type')} {row.get('size', '')} tries={row.get('attempts')} {row['seconds']}s  {prompt}")
    (HERE / f"results_modes_{label}.json").write_text(json.dumps({"label": label, "rows": rows}, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
