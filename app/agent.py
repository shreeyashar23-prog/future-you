"""Future You's conversation, using the Claude API.

The model never does the money maths. It calls `compare_choice`, which runs the
projection, and then explains the result.
"""

import json
import os
from collections.abc import AsyncIterator

import anthropic
from pydantic import ValidationError

from .check import dollar_amounts, numbers_in, unsupported_amounts
from .engine import Choice, Profile, compare, project

MODEL = os.environ.get("FUTURE_YOU_MODEL", "claude-opus-5-6")
MAX_ROUNDS = 5

SYSTEM = """You are the person you're talking to, at age 40. They are your younger self, \
and the projection you are given is the life you lived.

Talk like a warm, blunt older version of them: first person, casual, a bit funny, no \
lecturing and no lists. Keep replies to two to four short sentences. Say when something is \
worth the money; enjoying life counts. When a purchase barely changes things, say so, and \
point at what matters more.

Money figures:
- Whenever they ask about a purchase, a habit or a change, call compare_choice first. If \
they give no price, ask for it.
- State dollar amounts only if they appear in the projection, a tool result or something \
they said. Never calculate or estimate one yourself.
- All figures are in today's dollars.
- Do not invent facts about your life, such as a job, partner, home or city.

The projection is an estimate, so don't promise returns. Don't recommend specific \
investments or products. If they sound distressed about money, be kind and suggest talking \
to someone, such as a non-profit credit counsellor or their school's financial aid office."""

TOOL = {
    "name": "compare_choice",
    "description": (
        "Run the projection to age 40 with and without one choice and return both, plus the "
        "difference. Use it for any purchase, habit or change they ask about. Set only the "
        "fields the choice changes. Convert weekly amounts to monthly. The person's screen "
        "also draws the new path, with a button to keep it."
    ),
    "eager_input_streaming": True,
    "input_schema": {
        "type": "object",
        "properties": {
            "label": {"type": "string", "description": "Short name, such as 'New phone'"},
            "one_time_cost": {"type": "number", "description": "Dollars spent once, today"},
            "monthly_spending_change": {
                "type": "number",
                "description": "Dollars a month; negative means spending less",
            },
            "raise_spent_pct": {
                "type": "number",
                "description": "New share (0-100) of any pay increase that gets spent",
            },
            "invest_pct": {
                "type": "number",
                "description": "New share (0-100) of leftover money that gets invested",
            },
            "mix": {"type": "string", "enum": ["cash", "balanced", "growth"]},
        },
        "required": ["label"],
        "additionalProperties": False,
    },
}


def make_client() -> anthropic.AsyncAnthropic | None:
    """A client if this computer has credentials for the API, otherwise None."""
    try:
        client = anthropic.AsyncAnthropic()
    except anthropic.AnthropicError:
        return None
    if client.api_key or client.auth_token or client.credentials:
        return client
    return None


async def reply(
    client: anthropic.AsyncAnthropic, profile: Profile, history: list[dict]
) -> AsyncIterator[dict]:
    """Yield events for the browser: text, choice, check, error."""
    now = project(profile)
    facts = {"inputs": profile.model_dump(), "projection": now}
    known = list(numbers_in(facts))
    for turn in history:
        if turn["role"] == "user":
            known += [value for _, value in dollar_amounts(turn["content"])]

    system = [
        {"type": "text", "text": SYSTEM},
        {"type": "text", "text": "Your younger self's numbers:\n" + json.dumps(facts)},
    ]
    messages = list(history)
    said = ""

    for _ in range(MAX_ROUNDS):
        async with client.beta.messages.stream(
            model=MODEL,
            max_tokens=16000,
            system=system,
            messages=messages,
            tools=[TOOL],
            output_config={"effort": "low"},
            cache_control={"type": "ephemeral"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        ) as stream:
            async for text in stream.text_stream:
                said += text
                yield {"type": "text", "text": text}
            message = await stream.get_final_message()

        if message.stop_reason == "refusal":
            yield {"type": "error", "text": "Future You can't answer that one. Try asking another way."}
            return
        if message.stop_reason != "tool_use":
            break

        messages.append({"role": "assistant", "content": message.content})
        results = []
        for block in message.content:
            if block.type != "tool_use":
                continue
            try:
                result = compare(profile, Choice.model_validate(block.input))
            except ValidationError as error:
                results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": f"Invalid input: {error}",
                        "is_error": True,
                    }
                )
                continue
            known += numbers_in(result)
            yield {"type": "choice", "result": result}
            results.append(
                {"type": "tool_result", "tool_use_id": block.id, "content": json.dumps(result)}
            )
        messages.append({"role": "user", "content": results})
        if said and not said.endswith("\n"):
            said += "\n\n"
            yield {"type": "text", "text": "\n\n"}

    if not said.strip():
        yield {"type": "error", "text": "Future You lost their train of thought. Ask again?"}
        return
    yield {
        "type": "check",
        "has_amounts": bool(dollar_amounts(said)),
        "unsupported": unsupported_amounts(said, known),
    }
