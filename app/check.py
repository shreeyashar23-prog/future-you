"""Checks that dollar figures in a reply came from the projection or the person."""

import re
from collections.abc import Iterable

_MONEY = re.compile(r"\$\s?(\d[\d,]*(?:\.\d+)?)(?:\s?(k|m|thousand|million)\b)?", re.I)
_SCALE = {"k": 1e3, "thousand": 1e3, "m": 1e6, "million": 1e6}
TOLERANCE = 0.02  # allows "$297k" for $296,431


def dollar_amounts(text: str) -> list[tuple[str, float]]:
    found = []
    for match in _MONEY.finditer(text):
        value = float(match[1].replace(",", ""))
        found.append((match[0], value * _SCALE.get((match[2] or "").lower(), 1)))
    return found


def numbers_in(data) -> Iterable[float]:
    if isinstance(data, dict):
        for value in data.values():
            yield from numbers_in(value)
    elif isinstance(data, list):
        for value in data:
            yield from numbers_in(value)
    elif isinstance(data, (int, float)) and not isinstance(data, bool):
        yield abs(float(data))


def unsupported_amounts(reply: str, known: Iterable[float]) -> list[str]:
    known = list(known)
    return [
        written
        for written, value in dollar_amounts(reply)
        if not any(abs(value - k) <= max(1.0, k * TOLERANCE) for k in known)
    ]
