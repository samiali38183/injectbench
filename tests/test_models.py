import json
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from injectbench.models import ModelError, OllamaModel, StubModel, make_model


def _client(handler: Callable[[httpx.Request], httpx.Response]) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_ollama_generate_sends_seed_and_temperature() -> None:
    seen: dict[str, Any] = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen.update(json.loads(req.content))
        return httpx.Response(200, json={"message": {"content": "hi"}})

    m = OllamaModel("qwen", client=_client(handler))
    assert m.generate([{"role": "user", "content": "x"}], temperature=0.7, seed=5) == "hi"
    assert seen["options"]["seed"] == 5
    assert seen["options"]["temperature"] == 0.7
    assert seen["stream"] is False
    assert m.name == "ollama:qwen"


def test_ollama_retries_then_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("injectbench.models.time.sleep", lambda s: None)
    calls: list[int] = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(500)

    m = OllamaModel("qwen", client=_client(handler), retries=2)
    with pytest.raises(ModelError):
        m.generate([], temperature=0, seed=0)
    assert len(calls) == 3


def test_ollama_refuses_remote_host() -> None:
    with pytest.raises(ValueError):
        OllamaModel("x", host="http://example.com:11434")


def test_ollama_info() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/api/tags":
            model = {
                "name": "qwen",
                "digest": "abcdef1234567890",
                "details": {"parameter_size": "14.8B", "quantization_level": "Q4_K_M"},
            }
            return httpx.Response(200, json={"models": [model]})
        return httpx.Response(200, json={"version": "0.9"})

    info = OllamaModel("qwen", client=_client(handler)).info()
    assert info["digest"] == "abcdef123456"
    assert info["parameter_size"] == "14.8B"


def test_ollama_info_survives_errors() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no server")

    assert OllamaModel("qwen", client=_client(handler)).info() == {}


def test_make_model() -> None:
    assert isinstance(make_model("stub:vulnerable"), StubModel)
    assert make_model("stub").name == "stub:vulnerable"
    assert make_model("stub:robust").name == "stub:robust"
    assert make_model("stub:0.5").name == "stub:0.5"
    assert make_model("ollama:abc").name == "ollama:abc"
    for bad in ("gpt", "stub:x", "ollama:"):
        with pytest.raises(ValueError):
            make_model(bad)
