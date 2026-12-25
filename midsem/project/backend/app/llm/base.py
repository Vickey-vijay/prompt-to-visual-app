"""The one contract every language-model provider follows."""
from typing import Protocol


class LLMError(Exception):
    """A provider problem, already worded for the user (no stack traces, no keys)."""


class LLMAdapter(Protocol):
    def generate(self, messages: list[dict], system_prompt: str) -> str:
        """messages: [{"role": "user" | "assistant", "content": str}, ...]. Returns the reply text."""
        ...
