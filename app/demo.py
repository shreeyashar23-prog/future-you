"""Scripted replies, so the app can be tried without an AI key.

The numbers are real (same projection); only the wording is canned.
"""

import re

from .check import dollar_amounts
from .engine import Choice, Profile, compare, project

_MONTHLY = re.compile(r"\b(month|monthly|subscription|rent)\b|/\s?mo", re.I)
_WEEKLY = re.compile(r"\b(week|weekly)\b", re.I)
_LESS = re.compile(r"\b(save|cut|cancel|less|stop|cheaper)\b", re.I)


def money(value: float) -> str:
    return f"{'-' if value < 0 else ''}${abs(value):,.0f}"


def demo_reply(profile: Profile, message: str) -> tuple[str, dict | None]:
    amounts = dollar_amounts(message)
    if not amounts:
        now = project(profile)
        return (
            f"On the path you're on, I'm 40 with a net worth of {money(now['net_worth_at_40'])} "
            "in today's dollars. Ask me about something with a price, like "
            '"should I buy this $1,400 phone?" or "what if I cut $80 a month?"',
            None,
        )

    amount = amounts[0][1]
    if _MONTHLY.search(message) or _WEEKLY.search(message):
        per_month = amount * 52 / 12 if _WEEKLY.search(message) else amount
        change = -per_month if _LESS.search(message) else per_month
        change = max(-100_000, min(100_000, change))
        verb = "less" if change < 0 else "more"
        choice = Choice(label=f"{money(abs(change))} a month {verb}", monthly_spending_change=change)
    else:
        amount = min(amount, 1_000_000)
        choice = Choice(label=f"Spend {money(amount)} once", one_time_cost=amount)

    result = compare(profile, choice)
    gap = result["difference_at_40"]
    before, after = result["before"], result["after"]
    parts = [
        f"I remember this one. Without it I'm at {money(before['net_worth_at_40'])}. "
        f"With it, {money(after['net_worth_at_40'])}. "
        f"That's {money(abs(gap))} {'less' if gap < 0 else 'more'} by the time you're me."
    ]
    if result["goes_on_credit_card"] > 0:
        parts.append(
            f"You don't have enough set aside, so {money(result['goes_on_credit_card'])} "
            "would land on a credit card. That's the part I'd rethink."
        )
    return " ".join(parts), result
