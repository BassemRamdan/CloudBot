"""Groq API client wrapper supporting native tool calling and model configuration."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from groq import APIConnectionError, APIStatusError, AuthenticationError, Groq, RateLimitError

from config.settings import Settings, get_settings
from utils.logger import get_logger

logger = get_logger("cloudbot.agent.llm")


class LLMClientError(Exception):
    """Raised when Groq LLM initialization or inference fails."""

    def __init__(self, message: str, error_code: str = "LLMError") -> None:
        super().__init__(message)
        self.message = message
        self.error_code = error_code


class GroqLLMClient:
    """Thin, configurable wrapper around the official Groq Python SDK."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        client: Any = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._client = client

    @property
    def model(self) -> str:
        """Active Groq model identifier (configured via GROQ_MODEL)."""
        return self.settings.groq_model

    def _get_client(self) -> Groq:
        """Lazily construct the Groq client from configured API key."""
        if self._client is not None:
            return self._client
        if not self.settings.has_groq_key():
            raise LLMClientError(
                "GROQ_API_KEY is not configured. Add your Groq API key to .env before sending messages.",
                error_code="MissingGroqAPIKey",
            )
        self._client = Groq(api_key=self.settings.groq_api_key)
        return self._client

    def chat_completion(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        tool_choice: str = "auto",
        temperature: float = 0.2,
        max_tokens: int = 2048,
    ) -> Any:
        """Execute a Groq chat completion request with optional native tool calling."""
        client = self._get_client()
        kwargs: Dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = tool_choice

        try:
            return client.chat.completions.create(**kwargs)
        except AuthenticationError as exc:
            raise LLMClientError(
                "Groq authentication failed. Verify that GROQ_API_KEY in .env is valid.",
                error_code="GroqAuthError",
            ) from exc
        except RateLimitError as exc:
            raise LLMClientError(
                "Groq rate limit reached. Please wait a moment and try again.",
                error_code="GroqRateLimit",
            ) from exc
        except APIConnectionError as exc:
            raise LLMClientError(
                "Unable to connect to Groq API. Check your internet connection.",
                error_code="GroqConnectionError",
            ) from exc
        except APIStatusError as exc:
            status_code = getattr(exc, "status_code", "unknown")
            detail = str(exc)
            if status_code == 404 or "model" in detail.lower():
                raise LLMClientError(
                    f"Groq model '{self.model}' may be unavailable for this account ({detail}). "
                    "Update GROQ_MODEL in .env to an available tool-calling model.",
                    error_code="GroqModelError",
                ) from exc
            raise LLMClientError(
                f"Groq API error (status {status_code}): {detail}",
                error_code="GroqAPIError",
            ) from exc
        except Exception as exc:
            logger.exception("Unexpected error during Groq chat completion")
            raise LLMClientError(
                f"Unexpected LLM error: {exc}",
                error_code="UnexpectedLLMError",
            ) from exc

    def list_available_models(self) -> List[str]:
        """Query Groq for available model IDs on the active account."""
        client = self._get_client()
        try:
            response = client.models.list()
            return sorted(model.id for model in getattr(response, "data", []) if getattr(model, "id", None))
        except Exception as exc:
            raise LLMClientError(f"Failed to list Groq models: {exc}", error_code="GroqModelListError") from exc
