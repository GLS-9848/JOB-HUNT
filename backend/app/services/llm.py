"""One interface over the AI provider an administrator connects.

Resume content reaches a provider only through `for_user`, which refuses unless that person has
turned on AI processing.
"""
import json
import logging
from dataclasses import dataclass

import anthropic
import httpx
from pydantic import BaseModel, ValidationError

from ..models import User
from . import settings_store

log = logging.getLogger(__name__)

# Models that accept the server-side fallback option when a safety filter declines a request.
_FALLBACK_MODELS = {"claude-opus-5-6", "claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-6", "claude-sonnet-5-5",
                    "claude-fable-5-2", "claude-fable-5-1"}
DEFAULT_MODEL = "claude-opus-5-6"


class AIUnavailable(Exception):
    """Carries a message that is safe and useful to show to the person."""

    def __init__(self, message: str, code: str = "ai_error"):
        super().__init__(message)
        self.code = code


@dataclass
class LLM:
    provider: str
    model: str
    api_key: str
    base_url: str = ""

    def text(self, system: str, messages: list[dict], max_tokens: int = 8000) -> str:
        if self.provider == "anthropic":
            r = self._anthropic(lambda c, kw: self._stream(c, kw), system, messages, max_tokens)
            out = "".join(b.text for b in r.content if b.type == "text").strip()
        else:
            out = self._openai(system, messages, max_tokens)
        if not out:
            raise AIUnavailable("The AI provider returned an empty answer. Try again.")
        return out

    def structured[T: BaseModel](self, system: str, prompt: str, shape: type[T], max_tokens: int = 12000) -> T:
        messages = [{"role": "user", "content": prompt}]
        if self.provider == "anthropic":
            r = self._anthropic(lambda c, kw: c.beta.messages.parse(output_format=shape, **kw), system, messages, max_tokens)
            if r.stop_reason != "end_turn" or r.parsed_output is None:
                raise AIUnavailable("The AI provider returned an incomplete answer. Try again.")
            return r.parsed_output
        system += "\nReply with only a JSON object that fits this JSON Schema:\n" + json.dumps(shape.model_json_schema())
        raw = self._openai(system, messages, max_tokens, as_json=True)
        start, end = raw.find("{"), raw.rfind("}")
        try:
            return shape.model_validate_json(raw[start: end + 1])
        except ValidationError:
            raise AIUnavailable("The AI model returned an answer in the wrong format. Try again or choose another model.") from None

    # ------------------------------------------------------------------ providers
    @staticmethod
    def _stream(client, kw):
        with client.beta.messages.stream(**kw) as s:
            return s.get_final_message()

    def _anthropic(self, call, system, messages, max_tokens):
        client = anthropic.Anthropic(api_key=self.api_key, timeout=180, max_retries=2)
        kw = {"model": self.model, "max_tokens": max_tokens, "system": system, "messages": messages}
        if self.model in _FALLBACK_MODELS:
            kw |= {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
        try:
            r = call(client, kw)
        except ValidationError:
            raise AIUnavailable("The AI provider returned an incomplete answer. Try again.") from None
        except anthropic.AuthenticationError:
            raise AIUnavailable("The AI provider rejected the API key. An administrator can update it in Settings.", "ai_key") from None
        except anthropic.PermissionDeniedError:
            raise AIUnavailable(f"This API key cannot use the model {self.model}.", "ai_key") from None
        except anthropic.NotFoundError:
            raise AIUnavailable(f"The AI provider does not know the model “{self.model}”.", "ai_model") from None
        except anthropic.RateLimitError:
            raise AIUnavailable("The AI provider is rate limiting requests. Try again in a minute.") from None
        except anthropic.APIStatusError as e:
            log.warning("AI provider error %s: %s", e.status_code, e.message)
            raise AIUnavailable(f"The AI provider returned an error ({e.status_code}). Try again later.") from None
        except anthropic.APIConnectionError:
            raise AIUnavailable("Could not reach the AI provider. Check the server's internet connection.") from None
        if r.stop_reason == "refusal":
            raise AIUnavailable("The AI provider declined this request.")
        if r.stop_reason == "max_tokens":
            raise AIUnavailable("The answer was too long and got cut off. Ask for something shorter.")
        return r

    def _openai(self, system, messages, max_tokens, as_json=False) -> str:
        body = {"model": self.model, "messages": [{"role": "system", "content": system}, *messages], "max_tokens": max_tokens}
        if as_json:
            body["response_format"] = {"type": "json_object"}
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        try:
            r = httpx.post(self.base_url.rstrip("/") + "/chat/completions", json=body, headers=headers, timeout=180)
        except httpx.HTTPError:
            raise AIUnavailable("Could not reach the AI provider. Check its address in Settings.") from None
        if r.status_code in (401, 403):
            raise AIUnavailable("The AI provider rejected the API key. An administrator can update it in Settings.", "ai_key")
        if r.status_code == 404:
            raise AIUnavailable(f"The AI provider does not know the model “{self.model}”, or its address is wrong.", "ai_model")
        if r.status_code == 429:
            raise AIUnavailable("The AI provider is rate limiting requests. Try again in a minute.")
        if r.status_code >= 400:
            log.warning("AI provider error %s", r.status_code)
            raise AIUnavailable(f"The AI provider returned an error ({r.status_code}).")
        try:
            return (r.json()["choices"][0]["message"]["content"] or "").strip()
        except (KeyError, IndexError, ValueError, TypeError):
            raise AIUnavailable("The AI provider sent an answer this app could not read.") from None


def configured() -> LLM | None:
    c = settings_store.ai()
    if not c.get("provider"):
        return None
    return LLM(c["provider"], c.get("model") or DEFAULT_MODEL, c.get("api_key", ""), c.get("base_url", ""))


def for_user(user: User) -> LLM:
    llm = configured()
    if llm is None:
        raise AIUnavailable("No AI provider is connected yet. An administrator can add one in Settings.", "ai_not_configured")
    if user.ai_consent_at is None:
        raise AIUnavailable("AI processing is off for your account. Turn it on in Settings to use this.", "ai_consent")
    return llm


def available_to(user: User) -> bool:
    return user.ai_consent_at is not None and configured() is not None
