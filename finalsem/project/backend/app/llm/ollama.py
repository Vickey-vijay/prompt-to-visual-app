"""Ollama adapter: talks to a model running on this computer. No internet and no API key are needed.

Only the configured base URL (default http://127.0.0.1:11434) is ever contacted. Proxy settings from the
environment are ignored on purpose, so nothing can be sent anywhere else.
"""
import logging

import httpx

from .base import LLMError

log = logging.getLogger("app.llm.ollama")


class OllamaAdapter:
    def __init__(self, base_url: str, model: str, timeout: float = 300.0, client: httpx.Client | None = None):
        self._url = base_url.rstrip("/") + "/api/chat"
        self._model = model
        self._client = client or httpx.Client(timeout=timeout, trust_env=False)

    def generate(self, messages: list[dict], system_prompt: str) -> str:
        payload = {
            "model": self._model,
            "stream": False,
            "messages": [{"role": "system", "content": system_prompt}, *messages],
            "options": {"temperature": 0.4, "num_ctx": 8192},
        }
        try:
            response = self._client.post(self._url, json=payload)
        except httpx.ConnectError as exc:
            log.error("Ollama is not reachable: %r", exc)
            raise LLMError("Ollama is not running. Start the Ollama app and try again.") from exc
        except httpx.TimeoutException as exc:
            log.error("Ollama timed out: %r", exc)
            raise LLMError("The local model took too long. Try a shorter request or a smaller model.") from exc
        except httpx.HTTPError as exc:
            log.error("Ollama call failed: %r", exc)
            raise LLMError("Could not talk to the local model. Check that Ollama is running.") from exc
        if response.status_code == 404:
            raise LLMError(f"The model '{self._model}' is not installed. Run: ollama pull {self._model}")
        if response.status_code >= 400:
            log.error("Ollama error %s: %s", response.status_code, response.text[:300])
            raise LLMError("The local model returned an error. Check the Ollama window for details.")
        try:
            text = (response.json().get("message", {}).get("content") or "").strip()
        except ValueError as exc:
            raise LLMError("The local model sent a reply that could not be read.") from exc
        if not text:
            raise LLMError("The local model sent back an empty reply. Try rephrasing the request.")
        return text
