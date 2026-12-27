"""Runs the chat against a stand-in for the Claude API, so no key or network is used."""

import json

import anthropic
import httpx2
import pytest
from fastapi.testclient import TestClient

from app import main


def _stream(blocks: list[dict], stop_reason: str) -> str:
    events = [
        {
            "type": "message_start",
            "message": {
                "id": "msg_test", "type": "message", "role": "assistant", "model": "test",
                "content": [], "stop_reason": None, "stop_sequence": None,
                "usage": {"input_tokens": 1, "output_tokens": 1},
            },
        }
    ]
    for i, block in enumerate(blocks):
        if block["type"] == "text":
            start = {"type": "text", "text": ""}
            delta = {"type": "text_delta", "text": block["text"]}
        else:
            start = {**block, "input": {}}
            delta = {"type": "input_json_delta", "partial_json": json.dumps(block["input"])}
        events += [
            {"type": "content_block_start", "index": i, "content_block": start},
            {"type": "content_block_delta", "index": i, "delta": delta},
            {"type": "content_block_stop", "index": i},
        ]
    events += [
        {
            "type": "message_delta",
            "delta": {"stop_reason": stop_reason, "stop_sequence": None},
            "usage": {"output_tokens": 1},
        },
        {"type": "message_stop"},
    ]
    return "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events)


@pytest.fixture
def fake_claude(monkeypatch):
    replies, requests = [], []

    def handle(request):
        requests.append(json.loads(request.content))
        reply = replies.pop(0)
        if isinstance(reply, int):
            return httpx2.Response(reply, json={"type": "error", "error": {"type": "x", "message": "x"}})
        return httpx2.Response(200, text=reply, headers={"content-type": "text/event-stream"})

    fake = anthropic.AsyncAnthropic(
        api_key="test",
        max_retries=0,
        http_client=anthropic.DefaultAsyncHttpxClient(transport=httpx2.MockTransport(handle)),
    )
    monkeypatch.setattr(main, "client", fake)
    return replies, requests


def ask(message: str) -> list[dict]:
    profile = main.Profile().model_dump()
    response = TestClient(main.app).post("/api/chat", json={"profile": profile, "message": message})
    assert response.status_code == 200
    return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]


def tool_call(**inputs):
    return {"type": "tool_use", "id": "toolu_1", "name": "compare_choice", "input": inputs}


def test_choice_goes_through_the_projection(fake_claude):
    replies, requests = fake_claude
    replies += [
        _stream([tool_call(label="Phone", one_time_cost=1400)], "tool_use"),
        _stream([{"type": "text", "text": "That $1,400 phone? Barely noticed it."}], "end_turn"),
    ]
    events = ask("Should I buy a $1,400 phone?")
    assert [e["type"] for e in events] == ["choice", "text", "check", "done"]
    assert events[2] == {"type": "check", "has_amounts": True, "unsupported": []}
    sent_back = json.loads(requests[1]["messages"][-1]["content"][0]["content"])
    assert sent_back["difference_at_40"] == events[0]["result"]["difference_at_40"] < 0


def test_invented_figure_is_flagged(fake_claude):
    fake_claude[0].append(_stream([{"type": "text", "text": "You'll have $9,999,999!"}], "end_turn"))
    assert ask("How rich am I?")[1]["unsupported"] == ["$9,999,999"]


def test_bad_tool_input_is_returned_as_an_error(fake_claude):
    replies, requests = fake_claude
    replies += [
        _stream([tool_call(label="Phone", one_time_cost=-5)], "tool_use"),
        _stream([{"type": "text", "text": "What does it cost?"}], "end_turn"),
    ]
    events = ask("Phone?")
    assert "choice" not in [e["type"] for e in events]
    assert requests[1]["messages"][-1]["content"][0]["is_error"] is True


@pytest.mark.parametrize("status, words", [(401, "rejected"), (429, "rate limiting"), (500, "error")])
def test_api_failures_reach_the_person(fake_claude, status, words):
    fake_claude[0].append(status)
    events = ask("Hi")
    assert events[0]["type"] == "error" and words in events[0]["text"]
    assert events[-1]["type"] == "done"


def test_demo_mode_uses_the_same_numbers(monkeypatch):
    monkeypatch.setattr(main, "client", None)
    events = ask("What if I cut $80 a month?")
    assert events[0]["result"]["choice"]["monthly_spending_change"] == -80
    assert f"{events[0]['result']['after']['net_worth_at_40']:,}" in events[1]["text"]
