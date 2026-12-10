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
