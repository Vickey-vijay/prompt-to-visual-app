"""Pull the tagged code out of a model reply."""
import re
from dataclasses import dataclass

ALLOWED_TYPES = ("svg", "html", "chart", "video")
TAG_RE = re.compile(r"<visual\s+type\s*=\s*[\"']?(\w+)[\"']?\s*>(.*?)</visual\s*>", re.DOTALL | re.IGNORECASE)
FENCE_RE = re.compile(r"^```[\w-]*\s*\n|\n```\s*$")


@dataclass
class Extracted:
    visual_type: str
    code: str
    text: str  # what the model said outside the tag


class ExtractError(Exception):
    """The reply had no usable tagged code. The message is fed back to the model."""


def extract_visual(reply: str) -> Extracted:
    match = TAG_RE.search(reply)
    if not match:
        raise ExtractError('Your reply had no <visual type="svg|html|chart|video">...</visual> block. Answer again in the required format.')
    visual_type = match.group(1).lower()
    if visual_type not in ALLOWED_TYPES:
        raise ExtractError(f"The type '{visual_type}' is not allowed. Use one of: {', '.join(ALLOWED_TYPES)}.")
    code = match.group(2).strip()
    code = FENCE_RE.sub("", code).strip()  # models sometimes wrap code in markdown fences anyway
    if not code:
        raise ExtractError("The visual block was empty. Put the code inside the tag.")
    text = (reply[: match.start()] + reply[match.end():]).strip()
    return Extracted(visual_type, code, text)


def strip_visual(reply: str) -> str:
    """The reply as shown in the chat: the model's own words without the code block."""
    return TAG_RE.sub("", reply).strip()
