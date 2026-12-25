"""Prompt in, finished visual out: ask the model, extract the code, render it, retry on failure."""
import logging
import uuid
from dataclasses import dataclass
from pathlib import Path

from .extract import ExtractError, extract_visual
from .llm.base import LLMAdapter, LLMError
from .render.markup import MarkupError, clean_html, clean_svg
from .render.sandbox import SandboxError, run_chart_code, run_video_code
from .skill import skill_for

log = logging.getLogger("app.pipeline")

EXTENSIONS = {"svg": ".svg", "html": ".html", "chart": ".png", "video": ".mp4"}


@dataclass
class VisualResult:
    reply: str  # raw reply to store (keeps the code so the next turn can edit it)
    visual_type: str | None
    file_name: str | None
    error: str | None
    attempts: int


def _render(visual_type: str, code: str, settings) -> bytes:
    if visual_type == "svg":
        return clean_svg(code).encode("utf-8")
    if visual_type == "html":
        return clean_html(code).encode("utf-8")
    if visual_type == "video":
        return run_video_code(code, timeout=settings.sandbox_timeout, memory_mb=settings.sandbox_memory_mb,
                              max_seconds=settings.video_max_seconds, ffmpeg_timeout=settings.ffmpeg_timeout)
    return run_chart_code(code, timeout=settings.sandbox_timeout, memory_mb=settings.sandbox_memory_mb)


def make_visual(llm: LLMAdapter, history: list[dict], settings, user_dir: Path) -> VisualResult:
    """history ends with the new user message. Tries 1 + settings.max_retries times."""
    messages = list(history)
    last_error = "No attempt was made."
    last_reply = ""
    attempts = 0
    for attempts in range(1, settings.max_retries + 2):
        reply = llm.generate(messages, skill_for(settings.llm_provider))  # LLMError is allowed to bubble up: retrying will not help
        last_reply = reply
        try:
            parsed = extract_visual(reply)
            data = _render(parsed.visual_type, parsed.code, settings)
        except (ExtractError, MarkupError, SandboxError) as exc:
            last_error = str(exc)
            log.info("attempt %s failed: %s", attempts, last_error)
            messages = messages + [
                {"role": "assistant", "content": reply},
                {"role": "user", "content": f"Rendering failed: {last_error}\nFix the code and answer again in the same format."},
            ]
            continue
        user_dir.mkdir(parents=True, exist_ok=True)
        name = f"{uuid.uuid4().hex}{EXTENSIONS[parsed.visual_type]}"
        (user_dir / name).write_bytes(data)
        return VisualResult(reply, parsed.visual_type, f"{user_dir.name}/{name}", None, attempts)
    return VisualResult(last_reply, None, None, last_error, attempts)
