"""Gemini adapter (google-genai SDK). Provider errors become plain-English LLMError messages."""
import logging

from .base import LLMError

log = logging.getLogger("app.llm.gemini")


class GeminiAdapter:
    def __init__(self, api_key: str, model: str):
        if not api_key:
            raise LLMError("No Gemini API key is set. Add GEMINI_API_KEY to the .env file and restart.")
        from google import genai  # imported late so tests without the SDK still import the app

        self._client = genai.Client(api_key=api_key)
        self._model = model

    def generate(self, messages: list[dict], system_prompt: str) -> str:
        from google.genai import errors, types

        contents = [
            types.Content(role="model" if m["role"] == "assistant" else "user", parts=[types.Part(text=m["content"])])
            for m in messages
        ]
        config = types.GenerateContentConfig(system_instruction=system_prompt, temperature=0.4)
        try:
            response = self._client.models.generate_content(model=self._model, contents=contents, config=config)
        except errors.APIError as exc:
            log.error("Gemini API error %s: %s", getattr(exc, "code", "?"), exc)
            code = getattr(exc, "code", 0)
            if code == 429:
                raise LLMError("The Gemini free tier is busy or its limit is used up. Wait a minute and try again.") from exc
            if code in (400, 401, 403):
                raise LLMError("Gemini rejected the request. Check that the API key in the .env file is valid.") from exc
            raise LLMError("The Gemini service returned an error. Try again in a moment.") from exc
        except Exception as exc:  # network down, DNS, timeouts
            log.error("Gemini call failed: %r", exc)
            raise LLMError("Could not reach the Gemini service. Check the internet connection and try again.") from exc
        text = (getattr(response, "text", None) or "").strip()
        if not text:
            raise LLMError("The model sent back an empty reply. Try rephrasing the request.")
        return text
