import pytest

from app.engine import (
    CASH_RETURN, INFLATION, Choice, Profile, apply_choice, compare, investment_return, project,
)

FLAT = dict(
    age=30, income_now=0, income_later=0, work_age=30, spending=0, raise_spent_pct=0,
    invest_pct=0, savings=0, invested=0, loan=0, card=0,
)


def test_cash_grows_at_the_rate_left_after_inflation():
    p = Profile(**{**FLAT, "savings": 10_000})
    expected = 10_000 * ((1 + CASH_RETURN) / (1 + INFLATION)) ** 10
    assert project(p)["net_worth_at_40"] == pytest.approx(expected, abs=1)


def test_investments_match_the_compound_interest_formula():
    p = Profile(**{**FLAT, "invested": 10_000, "mix": "growth"})
    expected = 10_000 * ((1 + investment_return("growth")) / (1 + INFLATION)) ** 10
    assert project(p)["net_worth_at_40"] == pytest.approx(expected, abs=1)


def test_unpaid_loan_grows():
    p = Profile(**{**FLAT, "loan": 1_000, "loan_rate_pct": 7})
    result = project(p)
    assert result["net_worth_at_40"] == pytest.approx(-1_000 * (1.07 / 1.021) ** 10, abs=1)
    assert result["debt_free_age"] is None


def test_loan_paid_off_from_leftover_money():
    p = Profile(**{**FLAT, "income_now": 500, "income_later": 500, "loan": 1_000, "loan_rate_pct": 0})
    # Two payments of $500 clear it, helped slightly by inflation and pay growth.
    assert project(p)["debt_free_age"] == pytest.approx(30.2, abs=0.05)


def test_overspending_uses_cash_then_investments_then_card():
    p = Profile(savings=1_000, invested=500, card=0)
    after = apply_choice(p, Choice(label="Trip", one_time_cost=2_000))
    assert (after.savings, after.invested, after.card) == (0, 0, 500)


def test_running_short_every_month_ends_in_debt():
    p = Profile(**{**FLAT, "spending": 100})
    result = project(p)
    assert result["debt_at_40"] > 100 * 120  # card interest on top
    assert result["years_of_living_costs"] == 0


def test_spending_less_and_buying_nothing_never_hurts():
    p = Profile()
    assert compare(p, Choice(label="Cut back", monthly_spending_change=-50))["difference_at_40"] > 0
    assert compare(p, Choice(label="Nothing"))["difference_at_40"] == 0


def test_range_contains_the_middle():
    for point in project(Profile())["points"]:
        assert point["low"] <= point["net_worth"] <= point["high"]


def test_one_point_per_birthday():
    ages = [pt["age"] for pt in project(Profile(age=20))["points"]]
    assert ages == list(range(20, 41))
