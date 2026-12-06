"""Chat model by tier, structured output, and one-tier-up fallback on timeout or provider error."""
from langchain.chat_models import init_chat_model
from langchain_core.runnables import Runnable
from pydantic import BaseModel

from uepp.core.errors import ConfigError


def provider_errors(provider: str) -> tuple[type[BaseException], ...]:
    if provider == "anthropic":
        import anthropic

        # APITimeoutError is a subclass of APIConnectionError. Bad requests do not fall back.
        return (anthropic.APIConnectionError, anthropic.RateLimitError, anthropic.InternalServerError)
    if provider == "openai":
        import openai

        return (openai.APIConnectionError, openai.RateLimitError, openai.InternalServerError)
    raise ConfigError(f"Define the fallback error classes for provider {provider!r} in llm/factory.py")


class ConfigLLMFactory:
    def __init__(self, models_config: dict):
        self.config = models_config

    def _model(self, tier: str, schema: type[BaseModel]) -> Runnable:
        spec = self.config["tiers"][tier]
        model = init_chat_model(
            spec["model"], model_provider=self.config["provider"],
            max_tokens=spec["max_tokens"], timeout=spec["timeout_s"], max_retries=2,
        )
        # json_schema: native structured output. Claude models reject the forced tool call used by function_calling.
        return model.with_structured_output(schema, method="json_schema", include_raw=True)

    def structured(self, step: str, schema: type[BaseModel]) -> Runnable:
        """The model for one step. Runnable: messages -> {"parsed": schema | None, "parsing_error": ..., "raw": ...}."""
        tier = self.config["steps"][step]
        primary = self._model(tier, schema)
        fallback = self.config["tiers"][tier].get("fallback")
        if not fallback:
            return primary
        return primary.with_fallbacks(
            [self._model(fallback, schema)],
            exceptions_to_handle=provider_errors(self.config["provider"]),
        )
