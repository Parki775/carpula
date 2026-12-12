"""Pricing agent (LLM). Called only by the harness; it gets the inputs and nothing else."""

from typing import Protocol

import anthropic

from ..config import get_settings


class AgentTimeout(Exception):
    pass


class AgentError(Exception):
    def __init__(self, message: str, retryable: bool) -> None:
        super().__init__(message)
        self.retryable = retryable


class AgentRefused(Exception):
    pass


class Agent(Protocol):
    def __call__(self, system: str, user: str, schema: dict, timeout: float) -> str:
        """Returns the model's JSON text. Raises AgentTimeout, AgentError or AgentRefused."""
        ...


class ClaudeAgent:
    def __init__(self, model: str | None = None) -> None:
        self.model = model or get_settings().ai_model
        # The harness owns timeouts and retries, so the SDK's own retries are off.
        self.client = anthropic.Anthropic(max_retries=0)

    def __call__(self, system: str, user: str, schema: dict, timeout: float) -> str:
        try:
            response = self.client.with_options(timeout=timeout).beta.messages.create(
                model=self.model,
                max_tokens=4000,
                system=system,
                messages=[{"role": "user", "content": user}],
                # Short, factual task: low effort keeps it inside the timeout.
                output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}},
                # If a safety classifier declines, the API retries on a fallback model.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except anthropic.APITimeoutError as e:
            raise AgentTimeout(str(e)) from e
        except anthropic.APIConnectionError as e:
            raise AgentError(f"connection: {e}", retryable=True) from e
        except anthropic.RateLimitError as e:
            raise AgentError(f"rate limited: {e.message}", retryable=True) from e
        except anthropic.APIStatusError as e:
            raise AgentError(f"{e.status_code}: {e.message}", retryable=e.status_code >= 500) from e
        except anthropic.AnthropicError as e:  # e.g. no credentials configured
            raise AgentError(str(e), retryable=False) from e
        except (TypeError, ValueError) as e:  # e.g. no credentials: the SDK raises before sending
            raise AgentError(f"{type(e).__name__}: {e}", retryable=False) from e

        if response.stop_reason == "refusal":
            raise AgentRefused(getattr(response.stop_details, "category", None) or "refused")
        text = next((b.text for b in response.content if b.type == "text"), None)
        if text is None:
            raise AgentError(f"no text in response (stop_reason={response.stop_reason})", retryable=True)
        return text
