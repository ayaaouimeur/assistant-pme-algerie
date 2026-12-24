import json

import httpx
import pytest

from pme import llm

KEY = "cle-de-test"


def client(*replies):
    calls, replies = [], list(replies)

    def handler(request):
        calls.append(request)
        return replies.pop(0)

    return httpx.Client(transport=httpx.MockTransport(handler)), calls


def ok(payload):
    return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": json.dumps(payload)}]}}]})


@pytest.fixture(autouse=True)
def no_wait(monkeypatch):
    monkeypatch.setattr(llm.time, "sleep", lambda _: None)


def test_key_is_sent_in_a_header_only():
    http, calls = client(ok({"a": 1}))
    assert llm.Gemini(KEY, ("m1",), http).json("s", "u", {}) == ({"a": 1}, "m1")
    assert calls[0].headers["x-goog-api-key"] == KEY
    assert KEY not in str(calls[0].url) and KEY.encode() not in calls[0].content


def test_quota_moves_to_the_second_model():
    http, calls = client(httpx.Response(429, text="quota"), ok({"a": 2}))
    assert llm.Gemini(KEY, ("m1", "m2"), http).json("s", "u", {}) == ({"a": 2}, "m2")
    assert len(calls) == 2


def test_quota_on_every_model():
    http, _ = client(httpx.Response(429), httpx.Response(429))
    with pytest.raises(llm.QuotaError):
        llm.Gemini(KEY, ("m1", "m2"), http).json("s", "u", {})


def test_busy_model_is_retried_then_replaced():
    http, _ = client(httpx.Response(503), httpx.Response(503), ok({"a": 3}))
    assert llm.Gemini(KEY, ("m1", "m2"), http).json("s", "u", {})[1] == "m2"


def test_refused_key_gives_a_clear_message():
    http, _ = client(httpx.Response(400, text="API key not valid"))
    with pytest.raises(llm.LLMError, match="clé Gemini est refusée"):
        llm.Gemini(KEY, ("m1", "m2"), http).json("s", "u", {})


def sse(*parts):
    return httpx.Response(200, text="".join(f"data: {json.dumps({'candidates': [{'content': {'parts': [p]}}]})}\n\n" for p in parts))


def test_stream_yields_parts_and_hides_the_key():
    http, calls = client(sse({"text": "Bon"}, {"text": "jour"}))
    assert [p["text"] for p in llm.Gemini(KEY, ("m1",), http).stream("m1", "s", [], [])] == ["Bon", "jour"]
    assert KEY not in str(calls[0].url) and calls[0].headers["x-goog-api-key"] == KEY


def test_stream_retries_once_then_reports_a_busy_model():
    http, calls = client(httpx.Response(503), sse({"text": "ok"}))
    assert len(list(llm.Gemini(KEY, ("m1",), http).stream("m1", "s", []))) == 1 and len(calls) == 2
    http, _ = client(httpx.Response(429))
    with pytest.raises(llm.ModelBusy) as error:
        list(llm.Gemini(KEY, ("m1",), http).stream("m1", "s", []))
    assert error.value.quota


def test_stream_moves_on_when_the_model_is_slow():
    def slow(request):
        raise httpx.ReadTimeout("lent")

    with pytest.raises(llm.ModelBusy):
        list(llm.Gemini(KEY, ("m1",), httpx.Client(transport=httpx.MockTransport(slow))).stream("m1", "s", []))


def test_model_out_of_quota_is_tried_last_for_a_while():
    http, _ = client(httpx.Response(429))
    gemini = llm.Gemini(KEY, ("m1", "m2"), http)
    with pytest.raises(llm.ModelBusy):
        list(gemini.stream("m1", "s", []))
    assert gemini.models == ("m2", "m1")
    gemini.paused["m1"] = 0
    assert gemini.models == ("m1", "m2")
