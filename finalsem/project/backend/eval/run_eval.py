r"""Runs the ten fixed demo prompts one at a time against the configured model and records the result.

Usage (from backend/):  .venv\Scripts\python eval\run_eval.py <label>
Writes eval/results_<label>.json. A pause between prompts keeps the free tier happy. Not part of the unit tests.
"""
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from app.config import load_settings  # noqa: E402
from app.llm.base import LLMError  # noqa: E402
from app.llm.factory import build_adapter  # noqa: E402
from app.pipeline import make_visual  # noqa: E402


def main() -> None:
    label = sys.argv[1] if len(sys.argv) > 1 else "run"
    pause = float(sys.argv[2]) if len(sys.argv) > 2 else 2.0
    prompts_file = sys.argv[3] if len(sys.argv) > 3 else "demo_prompts.json"
    settings = load_settings()
    llm = build_adapter(settings)
    prompts = json.loads((HERE / prompts_file).read_text(encoding="utf-8"))
    out_dir = HERE / f"files_{label}"
    rows = []
    for number, prompt in enumerate(prompts, 1):
        started = time.time()
        row = {"n": number, "prompt": prompt, "provider": settings.llm_provider,
               "model": settings.ollama_model if settings.llm_provider == "ollama" else settings.gemini_model}
        for backoff in (0, 20, 45):  # retry only when the provider says it is busy
            if backoff:
                time.sleep(backoff)
            try:
                result = make_visual(llm, [{"role": "user", "content": prompt}], settings, out_dir)
                row.update(type=result.visual_type, file=result.file_name, error=result.error, attempts=result.attempts)
                break
            except LLMError as exc:
                row.update(type=None, file=None, error=f"provider: {exc}", attempts=0)
        row["seconds"] = round(time.time() - started, 1)
        row["ok"] = bool(row.get("file"))
        rows.append(row)
        print(f"{number:2d}. {'OK ' if row['ok'] else 'FAIL'} {row.get('type')} attempts={row.get('attempts')} {row['seconds']}s  {prompt}")
        time.sleep(pause)
    ok = sum(r["ok"] for r in rows)
    summary = {"label": label, "passed": ok, "total": len(rows), "rows": rows}
    (HERE / f"results_{label}.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"{ok}/{len(rows)} produced a picture")


if __name__ == "__main__":
    main()
