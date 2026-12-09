# MAESTRO-bench: run and trace experiments with pipelines of LLM agents.
# Copyright (C) 2025-2026 Université de Toulouse, CNRS (https://www.irit.fr/)
# Copyright (C) 2025-2026 Kosmos (https://www.kosmos-education.com/)
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.
#
# SPDX-License-Identifier: AGPL-3.0-or-later

import asyncio
from types import SimpleNamespace

import httpx
import litellm
import pytest

from core import llm


def _response(content="ok"):
    return SimpleNamespace(
        usage=SimpleNamespace(prompt_tokens=3, completion_tokens=2),
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
    )


def _rate_limit_error(headers=None):
    return litellm.RateLimitError(
        message="Rate limit exceeded",
        llm_provider="mistral",
        model="mistral-small",
        response=httpx.Response(
            429,
            headers=headers or {},
            request=httpx.Request("POST", "https://api.mistral.ai"),
        ),
    )


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    sleeps = []

    async def fake_sleep(delay):
        sleeps.append(delay)

    monkeypatch.setattr(llm.asyncio, "sleep", fake_sleep)
    monkeypatch.setattr(llm.litellm, "completion_cost", lambda **_: 0.0)
    return sleeps


def _call():
    return asyncio.run(
        llm.call_llm("mistral-small", "mistral", [{"role": "user", "content": "hi"}])
    )


def test_retries_rate_limit_then_succeeds(monkeypatch, no_sleep):
    outcomes = [_rate_limit_error(), _rate_limit_error(), _response("done")]

    async def fake_acompletion(**_):
        outcome = outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(llm.litellm, "acompletion", fake_acompletion)

    assert _call().content == "done"
    assert len(no_sleep) == 2


def test_honors_retry_after_header(monkeypatch, no_sleep):
    outcomes = [_rate_limit_error({"retry-after": "7"}), _response()]

    async def fake_acompletion(**_):
        outcome = outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(llm.litellm, "acompletion", fake_acompletion)

    _call()
    assert no_sleep == [7.0]


def test_gives_up_after_max_retries(monkeypatch, no_sleep):
    monkeypatch.setattr(llm, "LLM_MAX_RETRIES", 2)

    async def fake_acompletion(**_):
        raise _rate_limit_error()

    monkeypatch.setattr(llm.litellm, "acompletion", fake_acompletion)

    with pytest.raises(litellm.RateLimitError):
        _call()
    assert len(no_sleep) == 2


def test_does_not_retry_non_transient_errors(monkeypatch, no_sleep):
    calls = []

    async def fake_acompletion(**_):
        calls.append(1)
        raise ValueError("bad prompt")

    monkeypatch.setattr(llm.litellm, "acompletion", fake_acompletion)

    with pytest.raises(ValueError):
        _call()
    assert len(calls) == 1
    assert no_sleep == []


def test_rate_limiter_spaces_out_requests(no_sleep):
    limiter = llm._RateLimiter(rps=2)

    async def burst():
        for _ in range(3):
            await limiter.acquire()

    asyncio.run(burst())
    # First request goes immediately, the next two wait for their slot
    assert no_sleep == [pytest.approx(0.5, abs=0.05), pytest.approx(1.0, abs=0.05)]


def test_ollama_models_are_routed_through_ollama_chat():
    assert llm._resolve_model_id("llama3.2:3b", "ollama") == "ollama_chat/llama3.2:3b"
    # Already prefixed names are left alone
    assert (
        llm._resolve_model_id("ollama_chat/llama3.2", "ollama")
        == "ollama_chat/llama3.2"
    )


def test_ollama_is_configured_by_its_url_not_a_key(monkeypatch):
    monkeypatch.delenv("OLLAMA_API_BASE", raising=False)
    assert not llm.check_provider_available("ollama")

    monkeypatch.setenv("OLLAMA_API_BASE", "http://localhost:11434")
    assert llm.check_provider_available("ollama")


def test_providers_endpoint_says_what_each_env_var_holds(monkeypatch, session):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from api import providers
    from db import get_session

    monkeypatch.setenv("OLLAMA_API_BASE", "http://localhost:11434")
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    app = FastAPI()
    app.include_router(providers.router)
    app.dependency_overrides[get_session] = lambda: session

    by_name = {p["provider"]: p for p in TestClient(app).get("/providers").json()}

    assert by_name["ollama"] == {
        "provider": "ollama",
        "configured": True,
        "env_var": "OLLAMA_API_BASE",
        "kind": "url",
        "source": "instance",
        "key_hint": None,
        "can_store_key": False,
    }
    assert by_name["mistral"]["kind"] == "key"
    assert by_name["mistral"]["configured"] is False
    assert by_name["mistral"]["source"] is None


def test_each_api_key_has_its_own_rate_limit(monkeypatch):
    monkeypatch.setenv("MISTRAL_MAX_RPS", "2")
    llm._rate_limiters.clear()

    shared = llm._get_rate_limiter("mistral")
    assert llm._get_rate_limiter("Mistral", "instance") is shared
    mine = llm._get_rate_limiter("mistral", "key:aaaa")
    assert mine is not shared
    assert llm._get_rate_limiter("mistral", "key:aaaa") is mine
    assert llm._get_rate_limiter("mistral", "key:bbbb") is not mine
    llm._rate_limiters.clear()


def test_a_workspace_key_is_handed_to_litellm(monkeypatch):
    seen = []

    async def fake_acompletion(**kwargs):
        seen.append(kwargs)
        return _response()

    monkeypatch.setattr(llm.litellm, "acompletion", fake_acompletion)

    asyncio.run(
        llm.call_llm("m", "mistral", [{"role": "user", "content": "hi"}], api_key="sk-mine")
    )
    _call()

    assert seen[0]["api_key"] == "sk-mine"
    # Without one, LiteLLM reads the instance's from the environment
    assert "api_key" not in seen[1]


@pytest.mark.parametrize(
    ("provider", "temperature", "top_p"),
    [("mistral", 0, 1), ("mistral", 0.7, None), ("mistral", None, None), ("anthropic", 0, None)],
)
def test_greedy_sampling_on_mistral_sets_top_p(monkeypatch, provider, temperature, top_p):
    seen = []

    async def fake_acompletion(**kwargs):
        seen.append(kwargs)
        return _response()

    monkeypatch.setattr(llm.litellm, "acompletion", fake_acompletion)
    asyncio.run(
        llm.call_llm("m", provider, [{"role": "user", "content": "hi"}], temperature=temperature)
    )
    assert seen[0].get("top_p") == top_p


def test_no_temperature_is_sent_for_a_model_that_takes_none(monkeypatch):
    seen = []

    async def fake_acompletion(**kwargs):
        seen.append(kwargs)
        return _response()

    monkeypatch.setattr(llm.litellm, "acompletion", fake_acompletion)
    asyncio.run(
        llm.call_llm("m", "anthropic", [{"role": "user", "content": "hi"}], temperature=None)
    )
    assert "temperature" not in seen[0]


@pytest.mark.parametrize(
    ("provider", "model", "expected"),
    [
        ("google", "gemini-2.5-flash", "gemini/gemini-2.5-flash"),
        ("xai", "grok-4", "xai/grok-4"),
        ("openrouter", "openai/gpt-4o-mini", "openrouter/openai/gpt-4o-mini"),
    ],
)
def test_added_providers_get_their_litellm_prefix(provider, model, expected):
    assert llm._resolve_model_id(model, provider) == expected


class TestParams:
    @pytest.fixture
    def sent(self, monkeypatch):
        sent = {}

        async def fake_acompletion(**kwargs):
            sent.update(kwargs)
            return _response()

        monkeypatch.setattr(llm.litellm, "acompletion", fake_acompletion)
        return sent

    def call(self, **kwargs):
        return asyncio.run(
            llm.call_llm(
                "gpt-x", "openai", [{"role": "user", "content": "hi"}], **kwargs
            )
        )

    def test_are_sent_as_they_are(self, sent):
        self.call(params={"reasoning_effort": "high", "thinking": {"type": "adaptive"}})

        assert sent["reasoning_effort"] == "high"
        assert sent["thinking"] == {"type": "adaptive"}

    def test_get_past_litellm_s_list_of_what_a_provider_takes(self, sent):
        self.call(params={"reasoning_effort": "high", "top_k": 3})

        assert sent["allowed_openai_params"] == ["reasoning_effort", "top_k"]

    def test_none_leaves_litellm_s_checks_alone(self, sent):
        self.call()

        assert "allowed_openai_params" not in sent

    def test_the_step_s_max_tokens_wins(self, sent):
        self.call(max_tokens=500, params={"max_tokens": 4000})

        assert sent["max_tokens"] == 500

    def test_cannot_change_the_model_or_the_messages(self, sent):
        self.call(params={"top_k": 3})

        assert sent["model"] == "gpt-x"
        assert sent["messages"] == [{"role": "user", "content": "hi"}]

    def test_a_reserved_name_is_never_sent(self, sent):
        # Stored before the name was reserved: refused when it would be sent
        with pytest.raises(ValueError, match="'api_base' cannot be set"):
            self.call(params={"api_base": "https://elsewhere.example"})
        assert sent == {}


def test_mistral_keeps_a_top_p_its_model_sets(monkeypatch):
    sent = {}

    async def fake_acompletion(**kwargs):
        sent.update(kwargs)
        return _response()

    monkeypatch.setattr(llm.litellm, "acompletion", fake_acompletion)
    asyncio.run(
        llm.call_llm(
            "mistral-small",
            "mistral",
            [{"role": "user", "content": "hi"}],
            params={"top_p": 0.9},
        )
    )

    assert sent["top_p"] == 0.9
