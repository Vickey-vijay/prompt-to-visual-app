"""Choose the provider named by LLM_PROVIDER in the configuration."""
from ..config import Settings
from .base import LLMAdapter, LLMError


def build_adapter(settings: Settings) -> LLMAdapter:
    if settings.llm_provider == "gemini":
        from .gemini import GeminiAdapter

        return GeminiAdapter(settings.gemini_api_key, settings.gemini_model)
    raise LLMError(f"Unknown LLM_PROVIDER '{settings.llm_provider}'. Use 'gemini'.")
