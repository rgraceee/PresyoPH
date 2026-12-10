"""Budget Check page: inputs must survive collapsing the Step 1 card."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

from backend import data

PAGE = str(Path(__file__).resolve().parents[1] / "app" / "pages" / "budget_check.py")


def _text(at):
    return " ".join(m.value for m in at.markdown)


def _no_errors(at):
    assert not at.exception
    assert "greater than zero" not in _text(at)


def test_step1_inputs_survive_done_and_step2():
    at = AppTest.from_file(PAGE, default_timeout=60).run()
    at.number_input(key="bc_budget").set_value(12000.0).run()
    at.number_input(key="bc_household_size").set_value(3).run()
    at.number_input(key="bc_extra_pct").set_value(5.0).run()
    at.session_state["bc_period"] = 3
    at.run()

    at.button(key="bc_step1_done").click().run()
    _no_errors(at)

    # Several Step 2 interactions while the Step 1 inputs are not drawn.
    at.toggle(key="bc_split").set_value(True).run()
    _no_errors(at)
    food = data.ESSENTIALS[0]
    at.number_input(key=f"bc_alloc_{food}").set_value(2000.0).run()
    _no_errors(at)
    extra = next(c for c in data.EVERYTHING if c not in data.ESSENTIALS)
    at.multiselect(key="bc_added_categories").set_value([extra]).run()
    _no_errors(at)
    assert "3 person - ₱12,000 per month - 3 months" in _text(at)

    at.button(key="bc_step1_edit").click().run()
    _no_errors(at)
    assert at.number_input(key="bc_budget").value == 12000.0
    assert at.number_input(key="bc_household_size").value == 3
    assert at.number_input(key="bc_extra_pct").value == 5.0
    assert at.session_state["bc_period"] == 3


def test_budget_still_raised_by_allocations_after_done():
    at = AppTest.from_file(PAGE, default_timeout=60).run()
    at.number_input(key="bc_budget").set_value(1000.0).run()
    at.button(key="bc_step1_done").click().run()
    at.toggle(key="bc_split").set_value(True).run()
    at.number_input(key=f"bc_alloc_{data.ESSENTIALS[0]}").set_value(2500.0).run()
    _no_errors(at)
    assert at.session_state["bc_budget"] == 2500.0


def _banner(budget, months):
    result = data.budget_check(data.NATIONAL, budget, "Per month", months, 1)
    costs = {name: level["cost"] for name, level in result["levels"].items()}
    return costs, data.status_banner(result, split=False)


def test_banner_says_how_much_to_add_when_below_essentials():
    for months in (1, 3):
        costs, _ = _banner(1000.0, months)
        budget = costs["ESSENTIALS"] / months * 0.6
        _, (tone, _, support) = _banner(budget, months)
        short = costs["ESSENTIALS"] - budget * months
        assert tone == "short"
        assert f"Add about ₱{short / months:,.0f} per month" in support
        assert (f"(₱{short:,.0f} over the 3-month plan)" in support) == (months == 3)


def test_banner_between_essentials_and_everything_is_not_fully_covered():
    costs, _ = _banner(1000.0, 1)
    budget = (costs["ESSENTIALS"] + costs["EVERYTHING"]) / 2
    _, (_, headline, support) = _banner(budget, 1)
    assert headline == "Covers essentials, not everything"
    assert f"Add about ₱{costs['EVERYTHING'] - budget:,.0f} per month" in support
    assert "fully covered" in _banner(costs["EVERYTHING"] + 100, 1)[1][2]
