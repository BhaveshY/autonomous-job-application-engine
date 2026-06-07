"""LLM provider abstraction.

The engine runs offline by default. Optional providers are loaded only when
explicitly requested and configured through environment variables.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Protocol
from urllib.request import Request, urlopen

from .errors import ConfigError


class LLMProvider(Protocol):
    name: str

    def complete(self, prompt: str, *, system: str | None = None) -> str:
        """Return a completion for the prompt."""


@dataclass(frozen=True)
class OfflineLLMProvider:
    name: str = "offline"

    def complete(self, prompt: str, *, system: str | None = None) -> str:
        del prompt, system
        return ""


@dataclass(frozen=True)
class OpenAICompatibleProvider:
    """Small HTTP adapter for OpenAI-compatible chat-completions providers."""

    chat_completions_url: str
    model: str
    api_key: str
    name: str = "openai-compatible"
    timeout: float = 20.0

    def complete(self, prompt: str, *, system: str | None = None) -> str:
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        body = json.dumps({"model": self.model, "messages": messages, "temperature": 0}).encode(
            "utf-8"
        )
        request = Request(
            self.chat_completions_url,
            data=body,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with urlopen(request, timeout=self.timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
        return str(payload["choices"][0]["message"]["content"])


def provider_from_env(name: str | None = None) -> LLMProvider:
    provider_name = (name or os.getenv("AJA_LLM_PROVIDER") or "offline").lower()
    if provider_name in {"offline", "none"}:
        return OfflineLLMProvider()
    if provider_name == "openai-compatible":
        url = os.getenv("AJA_LLM_CHAT_COMPLETIONS_URL")
        model = os.getenv("AJA_LLM_MODEL")
        api_key = os.getenv("AJA_LLM_API_KEY")
        missing = [
            env_name
            for env_name, value in {
                "AJA_LLM_CHAT_COMPLETIONS_URL": url,
                "AJA_LLM_MODEL": model,
                "AJA_LLM_API_KEY": api_key,
            }.items()
            if not value
        ]
        if missing:
            raise ConfigError(
                "Missing environment variables for openai-compatible provider: "
                + ", ".join(missing)
            )
        return OpenAICompatibleProvider(
            chat_completions_url=str(url),
            model=str(model),
            api_key=str(api_key),
        )
    raise ConfigError(f"Unknown LLM provider: {provider_name}")
