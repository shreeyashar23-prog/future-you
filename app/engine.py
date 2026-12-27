"""The money projection. Every dollar figure in the app comes from this file.

Amounts are in today's dollars: growth rates have inflation taken out, so
"$50,000 at 40" means what $50,000 buys now.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

TARGET_AGE = 40

# FP Canada / Institute of Financial Planning, 2026 Projection Assumption Guidelines
INFLATION = 0.021
PAY_GROWTH = 0.031
CASH_RETURN = 0.024
BOND_RETURN = 0.032
STOCK_RETURN = 0.065  # rounded blend of Canadian (6.3%) and developed-market (6.6%) stocks

# Our own assumptions, not from the guidelines
FEE = 0.005
CARD_RATE = 0.1999
RANGE = 0.02  # the shaded band: investments return 2 points a year less or more

STOCK_SHARE = {"balanced": 0.6, "growth": 0.9}


class Profile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    age: int = Field(20, ge=16, le=39)
    income_now: float = Field(1200, ge=0, le=100_000)
    spending: float = Field(1100, ge=0, le=100_000)
    work_age: int = Field(23, ge=16, le=40)
    income_later: float = Field(3900, ge=0, le=100_000)
    raise_spent_pct: float = Field(70, ge=0, le=100)
    invest_pct: float = Field(50, ge=0, le=100)
    mix: Literal["cash", "balanced", "growth"] = "balanced"
    savings: float = Field(3000, ge=0, le=10_000_000)
    invested: float = Field(500, ge=0, le=10_000_000)
    loan: float = Field(12000, ge=0, le=10_000_000)
    loan_rate_pct: float = Field(5, ge=0, le=40)
    card: float = Field(0, ge=0, le=10_000_000)


class Choice(BaseModel):
    """Something the person is thinking of doing. Unset fields stay as they are."""

    model_config = ConfigDict(extra="forbid")

    label: str = Field(min_length=1, max_length=60)
    one_time_cost: float = Field(0, ge=0, le=1_000_000)
    monthly_spending_change: float = Field(0, ge=-100_000, le=100_000)
    raise_spent_pct: float | None = Field(None, ge=0, le=100)
    invest_pct: float | None = Field(None, ge=0, le=100)
    mix: Literal["cash", "balanced", "growth"] | None = None


def investment_return(mix: str) -> float:
    """Yearly return before inflation, after fees."""
    if mix == "cash":
        return CASH_RETURN
    stocks = STOCK_SHARE[mix]
    return stocks * STOCK_RETURN + (1 - stocks) * BOND_RETURN - FEE


def _monthly(yearly: float) -> float:
    """Turn a yearly rate into a monthly one with inflation removed."""
    return ((1 + yearly) / (1 + INFLATION)) ** (1 / 12) - 1


def _run(p: Profile, return_shift: float = 0.0) -> dict:
    cash, invested, loan, card = p.savings, p.invested, p.loan, p.card
    if p.mix == "cash":
        return_shift = 0.0
    r_cash = _monthly(CASH_RETURN)
    r_invest = _monthly(investment_return(p.mix) + return_shift)
    r_loan = _monthly(p.loan_rate_pct / 100)
    r_card = _monthly(CARD_RATE)
    pay_growth = _monthly(PAY_GROWTH)

    points = [{"age": p.age, "net_worth": cash + invested - loan - card}]
    debt_free_age = p.age if loan + card <= 0 else None
    months = (TARGET_AGE - p.age) * 12
    spending = p.spending

    for m in range(months):
        base = p.income_later if p.age + m / 12 >= p.work_age else p.income_now
        income = base * (1 + pay_growth) ** m
        spending = p.spending + p.raise_spent_pct / 100 * max(0.0, income - p.income_now)

        cash *= 1 + r_cash
        invested *= 1 + r_invest
        loan *= 1 + r_loan
        card *= 1 + r_card

        left = income - spending
        if left >= 0:
            # Dearest debt first, then split what remains.
            pay = min(left, card)
            card -= pay
            left -= pay
            pay = min(left, loan)
            loan -= pay
            left -= pay
            invested += left * p.invest_pct / 100
            cash += left * (1 - p.invest_pct / 100)
        else:
            cash, invested, card = _take(-left, cash, invested, card)

        in_debt = loan + card > 0.005
        if in_debt:
            debt_free_age = None
        elif debt_free_age is None:
            debt_free_age = round(p.age + (m + 1) / 12, 1)
        if (m + 1) % 12 == 0:
            points.append(
                {"age": p.age + (m + 1) // 12, "net_worth": cash + invested - loan - card}
            )

    return {
        "points": points,
        "cash": cash,
        "invested": invested,
        "debt": loan + card,
        "spending": spending,
        "debt_free_age": debt_free_age,
    }


def _take(amount: float, cash: float, invested: float, card: float):
    """Pay for something from cash, then investments, then a credit card."""
    use = min(amount, cash)
    cash, amount = cash - use, amount - use
    use = min(amount, invested)
    invested, amount = invested - use, amount - use
    return cash, invested, card + amount


def project(p: Profile) -> dict:
    mid = _run(p)
    low = _run(p, -RANGE)["points"]
    high = _run(p, RANGE)["points"]
    net = mid["points"][-1]["net_worth"]
    return {
        "net_worth_at_40": round(net),
        "low_at_40": round(low[-1]["net_worth"]),
        "high_at_40": round(high[-1]["net_worth"]),
        "cash_at_40": round(mid["cash"]),
        "invested_at_40": round(mid["invested"]),
        "debt_at_40": round(mid["debt"]),
        "monthly_spending_at_40": round(mid["spending"]),
        "years_of_living_costs": (
            round(max(0.0, net) / (12 * mid["spending"]), 1) if mid["spending"] > 0 else None
        ),
        "debt_free_age": mid["debt_free_age"],
        "points": [
            {
                "age": a["age"],
                "net_worth": round(a["net_worth"]),
                "low": round(b["net_worth"]),
                "high": round(c["net_worth"]),
            }
            for a, b, c in zip(mid["points"], low, high)
        ],
    }


def apply_choice(p: Profile, c: Choice) -> Profile:
    cash, invested, card = _take(c.one_time_cost, p.savings, p.invested, p.card)
    changes = {
        "savings": cash,
        "invested": invested,
        "card": card,
        "spending": max(0.0, p.spending + c.monthly_spending_change),
    }
    for name in ("raise_spent_pct", "invest_pct", "mix"):
        if getattr(c, name) is not None:
            changes[name] = getattr(c, name)
    return Profile(**{**p.model_dump(), **changes})


def compare(p: Profile, c: Choice) -> dict:
    """The future as it stands, next to the future with this choice made."""
    after_profile = apply_choice(p, c)
    before, after = project(p), project(after_profile)
    growth = (1 + _monthly(investment_return(p.mix))) ** (12 * (TARGET_AGE - p.age))
    return {
        "choice": c.model_dump(exclude_none=True),
        "before": before,
        "after": after,
        "difference_at_40": after["net_worth_at_40"] - before["net_worth_at_40"],
        "one_time_cost_if_invested_until_40": (
            round(c.one_time_cost * growth) if c.one_time_cost else None
        ),
        "goes_on_credit_card": round(after_profile.card - p.card),
        "profile_after": after_profile.model_dump(),
    }
