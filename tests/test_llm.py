import pytest

from rag_reforma.llm import RetryingLLM, is_transient


class Flaky:
    def __init__(self, errors):
        self.errors = list(errors)
        self.calls = 0

    def invoke(self, messages, **kwargs):
        self.calls += 1
        if self.errors:
            raise self.errors.pop(0)
        return "ok"


def test_retries_on_overload():
    inner = Flaky(
        [RuntimeError("503 UNAVAILABLE high demand"), RuntimeError("429 RESOURCE_EXHAUSTED")]
    )
    waits = []
    assert RetryingLLM(inner, waits=(5, 15, 30), sleep=waits.append).invoke([]) == "ok"
    assert inner.calls == 3 and waits == [5, 15]


def test_gives_up_after_last_wait():
    inner = Flaky([RuntimeError("503 UNAVAILABLE")] * 3)
    with pytest.raises(RuntimeError):
        RetryingLLM(inner, waits=(1, 2), sleep=lambda s: None).invoke([])
    assert inner.calls == 3


def test_does_not_retry_bad_key():
    inner = Flaky([ValueError("400 INVALID_ARGUMENT API key not valid")])
    with pytest.raises(ValueError):
        RetryingLLM(inner, waits=(1,), sleep=lambda s: None).invoke([])
    assert inner.calls == 1
    assert is_transient(RuntimeError("GoogleAPIError: 503 UNAVAILABLE"))
    assert not is_transient(RuntimeError("API key not valid"))
