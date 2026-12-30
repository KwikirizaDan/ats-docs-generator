from typing import Any

import pytest
from openai.resources.chat.completions import AsyncCompletions
from openai.types.chat import ChatCompletion

from app.agents.profile import (
    DeepSeekProfileExtractor,
    OpenAIProfileExtractor,
    make_profile_extractor,
)
from app.core.config import Settings
from tests.cv_factory import good_profile


def deepseek(settings: Settings) -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        database_url=settings.database_url,
        deepseek_api_key="test-key",
        deepseek_model="",
        openai_api_key="other-key",
    )


def fake_api(monkeypatch: pytest.MonkeyPatch, *contents: str) -> list[dict[str, Any]]:
    """Answer chat completions from `contents` in order; returns the captured requests."""
    calls: list[dict[str, Any]] = []
    answers = iter(contents)

    async def create(self: AsyncCompletions, **kwargs: Any) -> ChatCompletion:
        calls.append(kwargs)
        return ChatCompletion.model_validate(
            {
                "id": "1",
                "object": "chat.completion",
                "created": 1,
                "model": "deepseek-flash",
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {"role": "assistant", "content": next(answers)},
                    }
                ],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
            }
        )

    monkeypatch.setattr(AsyncCompletions, "create", create)
    return calls


def test_provider_choice(settings: Settings) -> None:
    assert make_profile_extractor(settings) is None
    chosen = deepseek(settings)
    assert isinstance(make_profile_extractor(chosen), DeepSeekProfileExtractor)
    assert (chosen.ai_provider, chosen.ai_model) == ("DeepSeek", "deepseek-flash")
    openai_only = chosen.model_copy(update={"deepseek_api_key": None})
    assert isinstance(make_profile_extractor(openai_only), OpenAIProfileExtractor)


async def test_deepseek_retries_a_blank_answer(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = fake_api(monkeypatch, "   ", good_profile().model_dump_json())
    profile, usage = await DeepSeekProfileExtractor(deepseek(settings)).extract("CV", None, [])

    assert profile == good_profile()
    assert (usage.input_tokens, usage.output_tokens) == (20, 10)
    assert len(calls) == 2
    assert calls[0]["model"] == "deepseek-flash"
    assert calls[0]["extra_body"] == {
        "response_format": {"type": "json_object"},
        "thinking": {"type": "disabled"},
    }


async def test_deepseek_error_does_not_quote_the_cv(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_api(monkeypatch, *['{"full_name": "Secret Person"}'] * 2)
    with pytest.raises(RuntimeError) as caught:
        await DeepSeekProfileExtractor(deepseek(settings)).extract("CV", None, [])
    assert "Secret" not in str(caught.value)
    assert caught.value.__cause__ is None and caught.value.__context__ is None
