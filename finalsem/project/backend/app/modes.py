"""Prompt modes: what kind of result the user wants and for which platform shape.

The two choices are sent as one short line after the user's text, for that request only.
The stored chat message keeps only what the user typed.
"""
from typing import Literal

Mode = Literal["auto", "image", "chart", "animation", "video"]
Format = Literal["free", "vertical", "square", "landscape"]

MODE_HINTS = {
    "auto": "",
    "image": "Make a still image (use type svg).",
    "chart": "Make a chart (use type chart).",
    "animation": "Make an animation (use type svg with animate elements).",
    "video": "Make a short video (use type video: define DURATION, FPS and make_frame(t) that returns a Pillow image; never save or open files).",
}

# size notes per platform shape: picture, chart and video
FORMAT_HINTS = {
    "free": "",
    "vertical": "Shape: vertical 9:16 for Reels and Shorts. Picture: viewBox 0 0 360 640. Chart: figsize (4.5, 8). Video frame: 360 by 640.",
    "square": "Shape: square 1:1 for posts. Picture: viewBox 0 0 500 500. Chart: figsize (6, 6). Video frame: 540 by 540.",
    "landscape": "Shape: landscape 16:9 for YouTube and slides. Picture: viewBox 0 0 640 360. Chart: figsize (8, 4.5). Video frame: 640 by 360.",
}


def request_hint(mode: str = "auto", fmt: str = "free") -> str:
    """One line to add after the user's text, or an empty string when both choices are the defaults."""
    parts = [MODE_HINTS.get(mode, ""), FORMAT_HINTS.get(fmt, "")]
    text = " ".join(p for p in parts if p)
    return f"[Output settings: {text}]" if text else ""
