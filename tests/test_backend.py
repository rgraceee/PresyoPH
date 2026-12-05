"""Tests for backend/data.py."""

import pandas as pd
import pytest

from backend import data

LAST_MONTH = pd.Timestamp("2026-11-01")
NCR = "National Capital Region (NCR)"


def test_national_cpi_covers_full_period():
    cpi = data.get_cpi()
    assert len(cpi) == 107
    assert cpi["date"].min() == pd.Timestamp("2018-01-01")
    assert cpi["date"].max() == LAST_MONTH
    assert cpi["value"].iloc[0] == 97.2
    assert cpi["value"].iloc[-1] == 138.5


def test_date_filter_is_inclusive():
    cpi = data.get_cpi(start="2020-01", end="2020-12")
    assert len(cpi) == 12
    assert cpi["date"].iloc[0] == pd.Timestamp("2020-01-01")
    assert cpi["date"].iloc[-1] == pd.Timestamp("2020-12-01")


def test_inflation_starts_2019():
    assert data.get_inflation()["date"].min() == pd.Timestamp("2019-01-01")


def test_purchasing_power_is_reciprocal_of_cpi():
    cpi = data.get_cpi().set_index("date")["value"]
    pp = data.get_purchasing_power().set_index("date")["value"]
    assert ((100 / cpi).round(2) - pp).abs().max() < 1e-9


def test_regional_and_category_series():
    assert len(data.get_cpi(area=NCR)) == 107
    food = data.get_inflation(item="01 - FOOD AND NON-ALCOHOLIC BEVERAGES")
    assert len(food) == 95


def test_series_wide_compares_areas():
    wide = data.get_series_wide("inflation", start="2026-01", areas=["PHILIPPINES", NCR])
    assert list(wide.columns) == ["PHILIPPINES", NCR]
    assert len(wide) == 11


def test_series_wide_rejects_areas_and_items_together():
    with pytest.raises(ValueError):
        data.get_series_wide("cpi", areas=["PHILIPPINES", NCR],
                             items=["0 - ALL ITEMS", "07 - TRANSPORT"])


@pytest.mark.parametrize("call", [
    lambda: data.get_cpi(area="Atlantis"),
    lambda: data.get_cpi(item="99 - NOTHING"),
    lambda: data.get_series("gdp"),
])
def test_invalid_arguments_raise_value_error(call):
    with pytest.raises(ValueError):
        call()


def test_lists_for_filters():
    assert len(data.list_areas("region")) == 18
    assert data.list_areas("national") == ["PHILIPPINES"]
    categories = data.list_categories()
    assert len(categories) == 13
    assert categories["code"].tolist() == [f"{i:02d}" for i in range(1, 14)]


def test_latest_values():
    latest = data.get_latest()
    assert latest["cpi"]["date"] == LAST_MONTH
    assert latest["cpi"]["value"] == 138.5
    assert latest["cpi"]["change"] == pytest.approx(-0.1)
    assert latest["inflation"]["value"] == 7.4
    assert set(latest) == set(data.INDICATORS)


def test_period_stats():
    stats = data.get_period_stats("cpi", start="2026-01", end="2026-08")
    assert stats["highest"]["value"] == 136.5
    assert stats["highest"]["date"] == pd.Timestamp("2026-04-01")
    assert stats["lowest"]["value"] == 131.0
    assert stats["months"] == 8


def test_category_comparison_is_ranked():
    ranking = data.get_category_comparison()
    assert len(ranking) == 13
    assert ranking["value"].is_monotonic_decreasing
    assert ranking["rank"].tolist() == list(range(1, 14))
    assert ranking.attrs["all_items"] == 7.4


def test_top_category_matches_ranking():
    top = data.get_top_category()
    assert top["item"] == data.get_category_comparison().iloc[0]["item"]


@pytest.mark.parametrize("indicator", data.INDICATORS)
def test_regional_comparison(indicator):
    table = data.get_regional_comparison(indicator)
    assert len(table) == 18
    assert table["value"].is_monotonic_decreasing
    national = table.attrs["national"]
    assert (table["value"] - national - table["difference_from_national"]).abs().max() < 1e-9


def test_fies_by_decile():
    table = data.get_fies_by_decile()
    assert len(table) == 11
    assert table["decile"].iloc[0] == "All Income Groups"
    assert table.loc[0, "income"] == 314.82


def test_fies_by_region_uses_cpi_region_names():
    table = data.get_fies_by_region()
    assert table["area"].tolist() == data.list_areas("region")
    assert (table["savings_rate"] > 0).all()


@pytest.mark.parametrize("horizon", [3, 6, 12])
@pytest.mark.parametrize("variable", data.INDICATORS)
def test_forecast_horizons(variable, horizon):
    forecast = data.get_forecast(variable, horizon)
    assert len(forecast) == horizon
    assert forecast["date"].iloc[0] == pd.Timestamp("2026-12-01")
    assert (forecast["lower"] <= forecast["forecast"]).all()
    assert (forecast["forecast"] <= forecast["upper"]).all()


def test_forecast_rejects_invalid_horizon():
    with pytest.raises(ValueError):
        data.get_forecast("cpi", 24)


def test_selected_model_is_used_by_default():
    final = data.get_final_model()
    assert data.get_forecast("cpi").equals(data.get_forecast("cpi", model=final))


def test_next_month_forecast():
    nxt = data.get_next_month_forecast()
    assert nxt["date"] == pd.Timestamp("2026-12-01")
    assert nxt["model"] == data.get_final_model()


def test_pooled_metrics_support_the_selection():
    metrics = data.get_model_metrics("cpi")
    assert len(metrics) == 5
    proposal = metrics[metrics["in_proposal"]]
    best = proposal.loc[proposal["rmse"].idxmin(), "model"]
    assert best == data.get_final_model()
    assert metrics.loc[metrics["is_selected_model"], "model"].tolist() == [best]


def test_main_test_metrics_by_period():
    rows = data.get_model_metrics("cpi", "main_test", "full test (Sep 2025 - Aug 2026)")
    assert (rows["n_months"] == 12).all()


def test_test_predictions_and_error_by_step():
    preds = data.get_test_predictions("cpi", "main_test", model="ARIMA")
    assert len(preds) == 12
    assert preds["actual"].notna().all()
    steps = data.get_error_by_step("cpi", model="ARIMA")
    assert steps["step"].tolist() == list(range(1, 13))


def test_budget_verdict_comfortable():
    base = data.estimate_budget(data.NATIONAL, 1000000, "Total for the period", 1, 4, extra_pct=0.0)
    upper = base["estimated_total_upper"]
    result = data.estimate_budget(data.NATIONAL, upper, "Total for the period", 1, 4, extra_pct=0.0)
    assert result["verdict_label"] == "Comfortable"


def test_budget_verdict_tight():
    base = data.estimate_budget(data.NATIONAL, 1000000, "Total for the period", 2, 4, extra_pct=0.0)
    expected = base["estimated_total"]
    upper = base["estimated_total_upper"]
    budget = (expected + upper) / 2
    result = data.estimate_budget(data.NATIONAL, budget, "Total for the period", 2, 4, extra_pct=0.0)
    assert result["verdict_label"] == "Tight"


def test_budget_verdict_short():
    base = data.estimate_budget(data.NATIONAL, 1000000, "Total for the period", 2, 4, extra_pct=0.0)
    expected = base["estimated_total"]
    result = data.estimate_budget(data.NATIONAL, expected * 0.5, "Total for the period", 2, 4, extra_pct=0.0)
    assert result["verdict_label"] == "Short"


def test_budget_min_comfortable():
    base = data.estimate_budget(data.NATIONAL, 1000000, "Total for the period", 2, 4, extra_pct=0.0)
    assert base["min_comfortable_total"] == base["estimated_total_upper"]
    assert base["min_comfortable_monthly"] == base["estimated_total_upper"]


def test_early_warning_classification():
    ew = data.get_early_warning(data.NATIONAL, horizon=3)
    assert ew["status"] in ("above_target", "within_target", "below_target")
    assert ew["mean_inflation"] is not None
    assert len(ew["months"]) == 3
    low, high = ew["thresholds"]
    assert low == 2.0
    assert high == 4.0


def test_regions_to_watch_sorted():
    watch = data.get_regions_to_watch(horizon=3)
    assert len(watch) >= 1
    inflations = [r["mean_inflation"] for r in watch]
    assert inflations == sorted(inflations, reverse=True)


def _level_costs():
    bc = data.budget_check(data.NATIONAL, 10**9, "Total for the period", 1, 4, extra_pct=0.0)
    assert "error" not in bc
    return {name: lv["cost"] for name, lv in bc["levels"].items()}


def test_level_costs_ordered():
    # ESSENTIALS <= EVERYTHING
    costs = _level_costs()
    assert costs["ESSENTIALS"] <= costs["EVERYTHING"]


def test_level_reached_brackets():
    # level_reached for three budget brackets
    costs = _level_costs()
    ess, everything = costs["ESSENTIALS"], costs["EVERYTHING"]
    r = data.budget_check(data.NATIONAL, ess * 0.5, "Total for the period", 1, 4, extra_pct=0.0)
    assert r["level_reached"] == "Below essentials"
    r = data.budget_check(data.NATIONAL, (ess + everything) / 2, "Total for the period", 1, 4, extra_pct=0.0)
    assert r["level_reached"] == "ESSENTIALS"
    r = data.budget_check(data.NATIONAL, everything * 2, "Total for the period", 1, 4, extra_pct=0.0)
    assert r["level_reached"] == "EVERYTHING"


def test_category_costs_sum_to_level_total():
    bc = data.budget_check(data.NATIONAL, 100000, "Total for the period", 2, 4, extra_pct=0.0)
    assert "error" not in bc
    for name in ("ESSENTIALS", "EVERYTHING"):
        rows = bc["levels"][name]["cat_rows"]
        total = sum(r["expected_cost"] for r in rows)
        assert abs(total - bc["levels"][name]["cost"]) < 0.01, name


def test_outlook_returns_three_months():
    bc = data.budget_check(data.NATIONAL, 50000, "Total for the period", 1, 4, extra_pct=0.0)
    assert "error" not in bc
    assert len(bc["outlook"]) == 3
    level = bc["level_reached"] if bc["level_reached"] in ("ESSENTIALS", "EVERYTHING") else "ESSENTIALS"
    expected_m1 = bc["levels"][level]["cost"] / bc["period_months"]
    assert abs(bc["outlook"][0]["level_cost"] - expected_m1) < 0.01


def test_outlook_monthly_budget_by_type_and_duration():
    # monthly_budget = budget for per-month; budget / duration for full-period.
    for period in (1, 2, 3):
        bc = data.budget_check(data.NATIONAL, 30000, "Per month", period, 4, extra_pct=0.0)
        assert "error" not in bc
        assert abs(bc["monthly_budget"] - 30000) < 0.01, (period, bc["monthly_budget"])
        bc = data.budget_check(data.NATIONAL, 90000, "Total for the period", period, 4, extra_pct=0.0)
        assert "error" not in bc
        assert abs(bc["monthly_budget"] - 90000 / period) < 0.01, (period, bc["monthly_budget"])


def test_per_month_gap_times_months_equals_full_period_gap():
    bc = data.budget_check(data.NATIONAL, 40000, "Total for the period", 3, 4, extra_pct=0.0)
    assert "error" not in bc
    if bc["next_level"] is not None:
        assert abs(bc["next_gap_per_month"] * bc["period_months"] - bc["next_gap_full"]) < 0.01


def _cat_expected(code):
    base = data.estimate_budget(data.NATIONAL, 100000, "Total for the period", 1, 4,
                                extra_pct=0.0, categories=[code])
    assert "error" not in base
    return base["estimated_total"]


def _split_bc(allocations, not_applicable=(), added_categories=(), budget=100000.0):
    return data.budget_check(data.NATIONAL, budget, "Total for the period", 1, 4,
                             extra_pct=0.0, allocations=allocations,
                             not_applicable=not_applicable, added_categories=added_categories)


def test_pure_functions_do_not_raise():
    cases = [
        {},  # split off
        {"01 - FOOD AND NON-ALCOHOLIC BEVERAGES": 3000.0,
         "04 - HOUSING, WATER, ELECTRICITY, GAS AND OTHER FUELS": 5000.0,
         "07 - TRANSPORT": 2000.0},  # split on, others 0
        {"01 - FOOD AND NON-ALCOHOLIC BEVERAGES": 3000.0},  # with N/A below
        {"09 - RECREATION, SPORT AND CULTURE": 1000.0},  # added category
    ]
    na_cases = [(), ("04 - HOUSING, WATER, ELECTRICITY, GAS AND OTHER FUELS",)]
    for alloc in cases:
        for na in na_cases:
            r = _split_bc(alloc, not_applicable=na)
            assert "error" not in r
            data.summary_headline(r, split=bool(alloc))
            data.needs_attention(r)


def test_summary_headline_split_mentions_short_not_covered():
    # Food 3000, Housing 5000, Transport 2000, others 0 -> Health & Education short.
    alloc = {
        "01 - FOOD AND NON-ALCOHOLIC BEVERAGES": 3000.0,
        "04 - HOUSING, WATER, ELECTRICITY, GAS AND OTHER FUELS": 5000.0,
        "07 - TRANSPORT": 2000.0,
    }
    r = _split_bc(alloc)
    headline, support = data.summary_headline(r, split=True)
    assert "everything is covered" not in headline
    assert "everything covered" not in headline
    # Health and Education are cheap essentials; with 0 planned they are Short/Tight.
    attn = data.needs_attention(r)
    attn_labels = {a["label"] for a in attn}
    health = "Health"
    education = "Education services"
    assert health in attn_labels or education in attn_labels, attn_labels


def test_na_never_short():
    code = "04 - HOUSING, WATER, ELECTRICITY, GAS AND OTHER FUELS"
    food = "01 - FOOD AND NON-ALCOHOLIC BEVERAGES"
    r = _split_bc({food: 5000.0}, not_applicable=(code,))
    assert code not in [x["category"] for x in r["per_category"]["rows"]]
    assert all(not (x["category"] == code and x["status"] == "Short")
               for x in r["per_category"]["rows"])


def test_plan_total_equals_budget():
    cats = [c for c in data.ESSENTIALS]
    E = sum(_cat_expected(c) for c in cats)
    # B < E
    r = _split_bc({}, budget=E * 0.6)
    plan = r["recommended_plan"]
    total = sum(c["suggested"] for c in plan["categories"])
    assert abs(total - E * 0.6) < 0.01
    # B >= E
    r = _split_bc({}, budget=E * 1.5)
    plan = r["recommended_plan"]
    total = sum(c["suggested"] for c in plan["categories"]) + plan["savings"]
    assert abs(total - E * 1.5) < 0.01
    for c in plan["categories"]:
        if c["category"] in cats:
            assert abs(c["suggested"] - _cat_expected(c["category"])) < 0.01


def test_not_applicable_excluded_and_never_short():
    code = "04 - HOUSING, WATER, ELECTRICITY, GAS AND OTHER FUELS"
    food = "01 - FOOD AND NON-ALCOHOLIC BEVERAGES"
    bc_normal = data.budget_check(data.NATIONAL, 1000000, "Total for the period", 1, 4, extra_pct=0.0)
    basic_normal = bc_normal["levels"]["ESSENTIALS"]["cost"]
    bc_na = _split_bc({food: 5000.0}, not_applicable=(code,))
    basic_na = bc_na["levels"]["ESSENTIALS"]["cost"]
    assert basic_na < basic_normal
    assert code not in [r["category"] for r in bc_na["per_category"]["rows"]]
    assert any(r["category"] == food for r in bc_na["per_category"]["rows"])
    assert all(not (r["category"] == code and r["status"] == "Short")
               for r in bc_na["per_category"]["rows"])


def test_status_thresholds():
    code = "01 - FOOD AND NON-ALCOHOLIC BEVERAGES"
    expected = _cat_expected(code)

    r = _split_bc({code: expected * 1.0})
    row = [x for x in r["per_category"]["rows"] if x["category"] == code][0]
    assert row["status"] == "Enough"

    r = _split_bc({code: expected * 0.95})
    row = [x for x in r["per_category"]["rows"] if x["category"] == code][0]
    assert row["status"] == "Tight"

    r = _split_bc({code: expected * 0.89})
    row = [x for x in r["per_category"]["rows"] if x["category"] == code][0]
    assert row["status"] == "Short"


def test_moves_respect_sources_and_remaining():
    food = "01 - FOOD AND NON-ALCOHOLIC BEVERAGES"
    transport = "07 - TRANSPORT"
    recreation = "09 - RECREATION, SPORT AND CULTURE"
    food_exp = _cat_expected(food)
    trans_exp = _cat_expected(transport)
    rec_exp = _cat_expected(recreation)
    allocations = {food: 0.0, transport: trans_exp * 2.0, recreation: rec_exp * 1.0}
    r = _split_bc(allocations, added_categories=[recreation])
    moves = r["reallocation_moves"]
    assert moves is not None
    total_moved = sum(m["amount"] for m in moves["moves"])
    assert total_moved <= moves["total_sources"] + 0.01
    assert abs(moves["remaining_shortfall"] - max(0.0, moves["total_shortfall"] - moves["total_sources"])) < 0.01
    assert len(moves["moves"]) <= 5


def test_effective_budget_raised_when_allocations_exceed():
    food = "01 - FOOD AND NON-ALCOHOLIC BEVERAGES"
    r = _split_bc({food: 200000.0}, budget=50000.0)
    assert r["budget_raised"] is True
    assert abs(r["effective_budget"] - 200000.0) < 0.01

def test_a1_split_results_match_pills():
    # Exact A1 case: allocations flow into budget_check; results reflect the
    # same dict the pills read from.
    alloc = {
        "01 - FOOD AND NON-ALCOHOLIC BEVERAGES": 3000.0,
        "04 - HOUSING, WATER, ELECTRICITY, GAS AND OTHER FUELS": 5000.0,
        "06 - HEALTH": 510.0,
        "07 - TRANSPORT": 1500.0,
        "10 - EDUCATION SERVICES": 0.0,
    }
    r = data.budget_check(data.NATIONAL, 10010.0, "Per month", 1, 2,
                          extra_pct=0.0, allocations=alloc)
    assert "error" not in r
    rows = {row["category"]: row for row in (r["per_category"] or {}).get("rows", [])}
    assert any(rows[c]["status"] == "Short" for c in ("01 - FOOD AND NON-ALCOHOLIC BEVERAGES", "06 - HEALTH", "10 - EDUCATION SERVICES") if c in rows)
    pf = r["planned_full"]
    assert abs(pf["01 - FOOD AND NON-ALCOHOLIC BEVERAGES"] - 3000.0) < 0.01
    assert abs(pf["04 - HOUSING, WATER, ELECTRICITY, GAS AND OTHER FUELS"] - 5000.0) < 0.01
    assert abs(pf["06 - HEALTH"] - 510.0) < 0.01
    assert abs(pf["07 - TRANSPORT"] - 1500.0) < 0.01
    assert abs(pf["10 - EDUCATION SERVICES"] - 0.0) < 0.01
    attn = {a["label"] for a in data.needs_attention(r)}
    assert "Food and non-alcoholic beverages" in attn
    assert "Education services" in attn
    tone, headline, support = data.status_banner(r, split=True)
    assert tone == "short"
    assert "Food" in headline and "Education" in headline
    assert headline != support


def test_status_banner_modes():
    # split off: below essentials -> short
    r = _split_bc({}, budget=100.0)
    tone, headline, support = data.status_banner(r, split=False)
    assert tone == "short"
    assert headline != support
    # split off: essentials -> good
    ess = sum(_cat_expected(c) for c in data.ESSENTIALS)
    r = _split_bc({}, budget=ess * 1.2)
    tone, headline, support = data.status_banner(r, split=False)
    assert tone == "good"
    assert headline != support
    # split off: everything -> good
    ever = sum(_cat_expected(c) for c in data.EVERYTHING)
    r = _split_bc({}, budget=ever * 2.0)
    tone, headline, support = data.status_banner(r, split=False)
    assert tone == "good"
    assert headline != support
    # split on: all Enough -> good
    alloc = {c: _cat_expected(c) for c in data.ESSENTIALS}
    r = _split_bc(alloc)
    tone, headline, support = data.status_banner(r, split=True)
    assert tone == "good"
    assert headline != support
    # split on: N/A never counted as short
    r = _split_bc({}, not_applicable=tuple(data.ESSENTIALS))
    tone, headline, support = data.status_banner(r, split=True)
    rows = {row["category"]: row for row in (r["per_category"] or {}).get("rows", [])}
    assert all(row["status"] != "Short" for row in rows.values())


def test_tiles_gap_surplus_and_labels():
    ess = sum(_cat_expected(c) for c in data.ESSENTIALS)
    for period in (1, 3):
        r = data.budget_check(data.NATIONAL, ess * 0.5, "Total for the period", period, 4,
                              extra_pct=0.0)
        assert "error" not in r
        if r["next_gap_full"] is not None:
            assert abs(r["next_gap_per_month"] * period - r["next_gap_full"]) < 0.01
    r = data.budget_check(data.NATIONAL, ess * 2.0, "Total for the period", 1, 4,
                          extra_pct=0.0)
    assert "error" not in r
    assert r["levels"]["ESSENTIALS"]["gap"] == 0.0


def test_should_render_results_true_only_when_budget_positive():
    from app.pages import budget_check as bc
    assert bc.should_render_results({bc._K_BUDGET: 0.0}) is False
    assert bc.should_render_results({bc._K_BUDGET: -5.0}) is False
    assert bc.should_render_results({bc._K_BUDGET: 0.01}) is True
    assert bc.should_render_results({bc._K_BUDGET: 10000.0}) is True
    assert bc.should_render_results({}) is False


def test_get_inputs_returns_all_default_keys():
    from app.pages import budget_check as bc
    keys = set(bc.get_inputs().keys())
    expected = {bc._K_REGION, bc._K_BUDGET, bc._K_BTYPE, bc._K_PERIOD,
                bc._K_HSIZE, bc._K_EXTRA, bc._K_SPLIT, bc._K_ADDED}
    assert keys == expected


def test_initial_step1_open_is_true():
    from app.pages import budget_check as bc
    import streamlit as st
    assert st.session_state.get("bc_step1_open") is True
