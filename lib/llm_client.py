"""LLM client using litellm for multi-provider support and usage tracking."""

import atexit
import asyncio
import json
import os

try:
    import litellm
    from litellm import completion, acompletion as _acompletion, completion_cost
    HAS_LITELLM = True
except ImportError:
    HAS_LITELLM = False


class BudgetExceededError(Exception):
    """Raised when LLM call or cost budget is exceeded."""
    pass


class LLMClient:
    """LLM client with usage tracking and optional budget limits.

    Supports any model provider via litellm (OpenAI, Anthropic, Google, etc.).
    Model format: "openai/gpt-4o", "anthropic/claude-sonnet-4-5-20250929", etc.

    Budget limits (optional, via env vars or constructor):
        LLM_MAX_CALLS: Maximum number of LLM calls
        LLM_MAX_COST: Maximum total cost in USD
    """

    def __init__(self, max_calls: int | None = None, max_cost: float | None = None):
        self.model = os.getenv("LLM_MODEL", "openai/gpt-4o-mini")
        self.api_key = os.getenv("LLM_API_KEY", os.getenv("OPENAI_API_KEY"))
        self.api_base = os.getenv("LLM_API_BASE", os.getenv("OPENAI_BASE_URL"))

        # Budget limits (env vars take precedence)
        env_max_calls = os.getenv("LLM_MAX_CALLS")
        env_max_cost = os.getenv("LLM_MAX_COST")
        self._max_calls = int(env_max_calls) if env_max_calls else max_calls
        self._max_cost = float(env_max_cost) if env_max_cost else max_cost

        # Usage tracking
        self._call_count = 0
        self._total_input_tokens = 0
        self._total_output_tokens = 0
        self._total_cost = 0.0

        if not HAS_LITELLM:
            raise RuntimeError("litellm package not installed. Run: pip install litellm")

        # Suppress litellm's verbose logging
        litellm.suppress_debug_info = True

        # Lock for async budget check + reservation
        self._async_lock = asyncio.Lock()

        # Persist usage to artifacts on exit (for Harbor auto-collection)
        atexit.register(self._save_usage)

    def _save_usage(self):
        """Write usage stats to /logs/artifacts/ for Harbor auto-collection."""
        if self._call_count == 0:
            return
        try:
            artifacts_dir = "/logs/artifacts"
            os.makedirs(artifacts_dir, exist_ok=True)
            with open(os.path.join(artifacts_dir, "llm_usage.json"), "w") as f:
                json.dump({"model": self.model, **self.usage}, f, indent=2)
        except OSError:
            pass  # Not in container or path not writable

    def _check_budget(self):
        """Raise BudgetExceededError if call or cost limit is reached."""
        if self._max_calls and self._call_count >= self._max_calls:
            raise BudgetExceededError(
                f"LLM call limit reached: {self._call_count}/{self._max_calls} calls used. "
                f"Total cost: ${self._total_cost:.4f}"
            )
        if self._max_cost and self._total_cost >= self._max_cost:
            raise BudgetExceededError(
                f"LLM cost limit reached: ${self._total_cost:.4f}/${self._max_cost:.4f}. "
                f"Total calls: {self._call_count}"
            )

    def completion(
        self,
        messages: list[dict],
        temperature: float | None = None,
        max_tokens: int | None = None,
        response_format: dict | None = None,
    ) -> str:
        """Chat completion with usage tracking.

        Args:
            messages: List of {"role": "user"|"system"|"assistant", "content": "..."}
            temperature: Sampling temperature (None = model default)
            max_tokens: Maximum number of tokens to generate (None = model default)
            response_format: Structured output format, e.g.
                {"type": "json_object"} or
                {"type": "json_schema", "json_schema": {"name": "...", "schema": {...}}}

        Returns:
            Response content string

        Raises:
            BudgetExceededError: If call or cost limit is reached
        """
        self._check_budget()

        kwargs = dict(
            model=self.model,
            messages=messages,
            api_key=self.api_key,
            drop_params=True,
        )
        if temperature is not None:
            kwargs["temperature"] = temperature
        if self.api_base:
            kwargs["api_base"] = self.api_base
        if max_tokens is not None:
            kwargs["max_completion_tokens"] = max_tokens
        if response_format is not None:
            kwargs["response_format"] = response_format

        response = completion(**kwargs)

        # Track usage
        self._call_count += 1
        if response.usage:
            self._total_input_tokens += response.usage.prompt_tokens or 0
            self._total_output_tokens += response.usage.completion_tokens or 0
        try:
            self._total_cost += completion_cost(completion_response=response)
        except Exception:
            pass  # Cost calculation may fail for custom/local models

        return response.choices[0].message.content

    async def acompletion(
        self,
        messages: list[dict],
        temperature: float | None = None,
        max_tokens: int | None = None,
        response_format: dict | None = None,
    ) -> str:
        """Async chat completion with usage tracking.

        Args:
            messages: List of {"role": "user"|"system"|"assistant", "content": "..."}
            temperature: Sampling temperature (None = model default)
            max_tokens: Maximum number of tokens to generate (None = model default)
            response_format: Structured output format, e.g.
                {"type": "json_object"} or
                {"type": "json_schema", "json_schema": {"name": "...", "schema": {...}}}

        Returns:
            Response content string

        Raises:
            BudgetExceededError: If call or cost limit is reached
        """
        async with self._async_lock:
            self._check_budget()
            self._call_count += 1

        kwargs = dict(
            model=self.model,
            messages=messages,
            api_key=self.api_key,
            drop_params=True,
        )
        if temperature is not None:
            kwargs["temperature"] = temperature
        if self.api_base:
            kwargs["api_base"] = self.api_base
        if max_tokens is not None:
            kwargs["max_completion_tokens"] = max_tokens
        if response_format is not None:
            kwargs["response_format"] = response_format

        response = await _acompletion(**kwargs)

        if response.usage:
            self._total_input_tokens += response.usage.prompt_tokens or 0
            self._total_output_tokens += response.usage.completion_tokens or 0
        try:
            self._total_cost += completion_cost(completion_response=response)
        except Exception:
            pass  # Cost calculation may fail for custom/local models

        return response.choices[0].message.content

    @property
    def usage(self) -> dict:
        """Current usage statistics.

        Returns dict with:
            calls: Number of LLM calls made
            max_calls: Call limit (None if unlimited)
            remaining_calls: Calls remaining (None if unlimited)
            input_tokens: Total input tokens used
            output_tokens: Total output tokens used
            total_cost_usd: Total cost in USD
            max_cost_usd: Cost limit (None if unlimited)
        """
        remaining_calls = None
        if self._max_calls:
            remaining_calls = max(0, self._max_calls - self._call_count)

        return {
            "calls": self._call_count,
            "max_calls": self._max_calls,
            "remaining_calls": remaining_calls,
            "input_tokens": self._total_input_tokens,
            "output_tokens": self._total_output_tokens,
            "total_cost_usd": round(self._total_cost, 6),
            "max_cost_usd": self._max_cost,
        }
