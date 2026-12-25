"""Choose the provider named by LLM_PROVIDER in the configuration."""
from ..config import Settings
from .base import LLMAdapter, LLMError


def build_adapter(settings: Settings) -> LLMAdapter:
    if settings.llm_provider == "gemini":
        from .gemini import GeminiAdapter

        return GeminiAdapter(settings.gemini_api_key, settings.gemini_model)
    if settings.llm_provider == "ollama":
        from .ollama import OllamaAdapter

        return OllamaAdapter(settings.ollama_url, settings.ollama_model, settings.ollama_timeout)
    raise LLMError(f"Unknown LLM_PROVIDER '{settings.llm_provider}'. Use 'gemini' or 'ollama'.")
