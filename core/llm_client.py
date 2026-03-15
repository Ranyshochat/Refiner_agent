from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Literal, Optional


ProviderName = Literal["openai", "anthropic"]


@dataclass
class LLMConfig:
    provider: ProviderName
    model: str
    api_key: str
    max_retries: int = 3
    temperature: float = 0.1

    @classmethod
    def from_env(
        cls,
        provider_override: Optional[str] = None,
        model_override: Optional[str] = None,
    ) -> "LLMConfig":
        """
        Build configuration based on environment variables and optional CLI overrides.

        Selection rules:
        - If provider_override is given, use it (and require corresponding API key).
        - Else, if REFINER_PROVIDER is set, use it.
        - Else, infer provider from which API key is present:
          - If only OPENAI_API_KEY is set -> openai.
          - If only ANTHROPIC_API_KEY is set -> anthropic.
          - If both set -> default to openai.
        """
        openai_key = os.getenv("OPENAI_API_KEY")
        anthropic_key = os.getenv("ANTHROPIC_API_KEY")

        provider: Optional[ProviderName]
        if provider_override:
            provider = provider_override.lower()  # type: ignore[assignment]
        else:
            env_provider = os.getenv("REFINER_PROVIDER")
            if env_provider:
                provider = env_provider.lower()  # type: ignore[assignment]
            else:
                if openai_key and not anthropic_key:
                    provider = "openai"
                elif anthropic_key and not openai_key:
                    provider = "anthropic"
                elif openai_key and anthropic_key:
                    provider = "openai"
                else:
                    raise RuntimeError(
                        "No LLM provider configured. Set OPENAI_API_KEY or "
                        "ANTHROPIC_API_KEY (and optionally REFINER_PROVIDER)."
                    )

        if provider not in ("openai", "anthropic"):
            raise ValueError(f"Unsupported provider: {provider}")

        if provider == "openai":
            api_key = openai_key
            default_model = "gpt-4.1-mini"
        else:
            api_key = anthropic_key
            default_model = "claude-3-5-sonnet-latest"

        if not api_key:
            raise RuntimeError(
                f"API key for provider '{provider}' is not set. "
                f"Expected {'OPENAI_API_KEY' if provider == 'openai' else 'ANTHROPIC_API_KEY'}."
            )

        model = model_override or os.getenv("REFINER_MODEL") or default_model

        return cls(
            provider=provider,  # type: ignore[arg-type]
            model=model,
            api_key=api_key,
        )


class LLMClient:
    """
    Thin wrapper over OpenAI / Anthropic python SDKs.
    The tool is intentionally minimal so it is easy to swap implementations later.
    """

    def __init__(self, config: LLMConfig) -> None:
        self.config = config

        if config.provider == "openai":
            try:
                from openai import OpenAI  # type: ignore[import]
            except ImportError as exc:  # pragma: no cover - import-time failure
                raise RuntimeError(
                    "openai python package is required for OpenAI provider. "
                    "Install it with `pip install openai`."
                ) from exc

            self._client = OpenAI(api_key=config.api_key)
        else:
            try:
                import anthropic  # type: ignore[import]
            except ImportError as exc:  # pragma: no cover - import-time failure
                raise RuntimeError(
                    "anthropic python package is required for Anthropic provider. "
                    "Install it with `pip install anthropic`."
                ) from exc

            self._client = anthropic.Anthropic(api_key=config.api_key)

    def complete(self, prompt: str, max_tokens: int = 2048) -> str:
        """
        Execute a text-only completion call with simple retry/backoff.
        """
        delay = 1.0
        last_error: Optional[Exception] = None

        for _ in range(self.config.max_retries):
            try:
                if self.config.provider == "openai":
                    return self._complete_openai(prompt, max_tokens=max_tokens)
                return self._complete_anthropic(prompt, max_tokens=max_tokens)
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                time.sleep(delay)
                delay *= 2.0

        raise RuntimeError(f"LLM completion failed after retries: {last_error}")  # pragma: no cover

    def _complete_openai(self, prompt: str, max_tokens: int) -> str:
        response = self._client.responses.create(  # type: ignore[attr-defined]
            model=self.config.model,
            input=prompt,
            max_output_tokens=max_tokens,
            temperature=self.config.temperature,
        )
        # New OpenAI Responses API returns a list of output content blocks
        parts = []
        for item in response.output[0].content:  # type: ignore[index]
            if item.type == "output_text":
                parts.append(item.text)
        return "\n".join(parts).strip()

    def _complete_anthropic(self, prompt: str, max_tokens: int) -> str:
        response = self._client.messages.create(  # type: ignore[attr-defined]
            model=self.config.model,
            max_tokens=max_tokens,
            temperature=self.config.temperature,
            messages=[{"role": "user", "content": prompt}],
        )
        parts = []
        for block in response.content:
            if getattr(block, "type", None) == "text":
                parts.append(block.text)
        return "\n".join(parts).strip()

