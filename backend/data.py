"""Data access layer for the PresyoPH dashboard."""

import pandas as pd
import numpy as np

from backend import sources

INDICATORS = ("cpi", "inflation", "purchasing_power")
NATIONAL = "PHILIPPINES"
ALL_ITEMS = "0 - ALL ITEMS"
FORECAST_HORIZONS = range(1, 13)
EVALUATIONS = ("pooled", "main_test", "rolling_fold", "rolling_average")

INDICATOR_LABELS = {
    "cpi": "Consumer Price Index (2018 = 100)",
    "inflation": "Inflation rate (%)",
    "purchasing_power": "Purchasing power of the peso",
}

CATEGORY_LABELS = {
    "01": "Food and non-alcoholic beverages",
    "02": "Alcoholic beverages and tobacco",
    "03": "Clothing and footwear",
    "04": "Housing, water, electricity, gas and other fuels",
    "05": "Furnishings, household equipment and maintenance",
    "06": "Health",
    "07": "Transport",
    "08": "Information and communication",
    "09": "Recreation, sport and culture",
    "10": "Education services",
    "11": "Restaurants and accommodation services",
    "12": "Financial services",
    "13": "Personal care and miscellaneous goods and services",
}

# ── Budget check category scope ─────────────────────────────────────────────
# FIES 2023 reports a single total expenditure figure (Average Expenditure) but
# no per-category breakdown, so per-category costs are estimated by applying
# fixed share weights to the FIES total. These weights are assumptions (not PSA
# figures) and are clearly marked as such in the UI. Item strings use the
# ``"XX - LABEL"`` format used by the CPI/inflation price tables.
ESSENTIALS = [
    "01 - FOOD AND NON-ALCOHOLIC BEVERAGES",
    "04 - HOUSING, WATER, ELECTRICITY, GAS AND OTHER FUELS",
    "06 - HEALTH",
    "07 - TRANSPORT",
    "10 - EDUCATION SERVICES",
]
EVERYTHING = [f"{code} - {CATEGORY_LABELS[code].upper()}" for code in sorted(CATEGORY_LABELS)]
EXTRAS = [c for c in EVERYTHING if c not in ESSENTIALS]

LEVELS = [("ESSENTIALS", ESSENTIALS), ("EVERYTHING", EVERYTHING)]
LEVEL_NAMES = ["ESSENTIALS", "EVERYTHING"]

# Share of total household expenditure attributed to each category. Assumed
# weights (sum to 100.0 across all 13 categories); used to split the FIES total
# across categories within each level (renormalized per level).
CATEGORY_SHARE_WEIGHTS = {
    "01 - FOOD AND NON-ALCOHOLIC BEVERAGES": 42.0,
    "04 - HOUSING, WATER, ELECTRICITY, GAS AND OTHER FUELS": 24.0,
    "06 - HEALTH": 7.0,
    "07 - TRANSPORT": 9.0,
    "10 - EDUCATION SERVICES": 5.0,
    "02 - ALCOHOLIC BEVERAGES AND TOBACCO": 3.0,
    "03 - CLOTHING AND FOOTWEAR": 3.0,
    "05 - FURNISHINGS, HOUSEHOLD EQUIPMENT AND MAINTENANCE": 2.0,
    "08 - INFORMATION AND COMMUNICATION": 1.0,
    "09 - RECREATION, SPORT AND CULTURE": 1.0,
    "11 - RESTAURANTS AND ACCOMMODATION SERVICES": 1.0,
    "12 - FINANCIAL SERVICES": 0.5,
    "13 - PERSONAL CARE AND MISCELLANEOUS GOODS AND SERVICES": 1.5,
}

# Status thresholds for per-category planned vs expected (ratio = planned / expected).
RATIO_ENOUGH = 1.0
RATIO_TIGHT = 0.90
RATIO_SHORT = 0.90  # below this is "Short"

# Cut/delay order for non-essentials (maps to the "XX - LABEL" item strings).
NON_ESSENTIAL_CUT_ORDER = [
    "02 - ALCOHOLIC BEVERAGES AND TOBACCO",
    "09 - RECREATION, SPORT AND CULTURE",
    "11 - RESTAURANTS AND ACCOMMODATION SERVICES",
    "03 - CLOTHING AND FOOTWEAR",
    "05 - FURNISHINGS, HOUSEHOLD EQUIPMENT AND MAINTENANCE",
    "13 - PERSONAL CARE AND MISCELLANEOUS GOODS AND SERVICES",
    "08 - INFORMATION AND COMMUNICATION",
    "12 - FINANCIAL SERVICES",
]


def _category_label_for_item(item):
    """Return the human label for a price-table item string ('XX - LABEL')."""
    code = item.split(" - ", 1)[0]
    return CATEGORY_LABELS.get(code, item.split(" - ", 1)[-1])


def _level_category_rows(level_total, categories):
    """Per-category expected cost, share of the level total, and budget at mix."""
    weights = {c: CATEGORY_SHARE_WEIGHTS.get(c, 0.0) for c in categories}
    wsum = sum(weights.values()) or 1.0
    rows = []
    for c in categories:
        w = weights[c]
        share = w / wsum * 100.0
        rows.append({
            "category": c,
            "label": _category_label_for_item(c),
            "expected_cost": level_total * (w / wsum),
            "share_pct": share,
        })
    return rows


def _outlook_level_name(level_reached):
    return level_reached if level_reached in LEVEL_NAMES else "ESSENTIALS"


def budget_check(region, budget, budget_type, period_months, household_size,
                 extra_pct=0.0, allocations=None, not_applicable=(),
                 added_categories=()):
    """Affordability-levels budget check with optional category split.

    Reuses ``estimate_budget`` (Per month vs Full period, 1-3 month duration,
    household size, CPI growth, extra price-rise buffer) as the single source of
    truth for every level cost, so the summary, level cards, per-category check,
    plan, chart and table all read from one result.

    ``allocations`` maps a category item string ("XX - LABEL") to a peso amount
    expressed in the same basis as ``budget_type`` (per-month amounts are scaled
    to the full period). ``not_applicable`` lists essentials the user excludes
    (e.g. owns their home). ``added_categories`` lists non-essentials the user
    wants priced.

    Never raises; returns an ``error`` key when data is missing.
    """
    if budget is None or budget <= 0:
        return {"error": "Please enter a budget greater than zero."}

    not_applicable = set(not_applicable)
    added_categories = list(added_categories)

    # ── Full-period budget total (reuses estimate_budget's rule) ──────────
    budget_total = float(budget) * period_months if budget_type == "Per month" else float(budget)

    # ── Level costs: exclude not-applicable categories from every level ────
    level_results = {}
    for name, cats in LEVELS:
        effective_cats = [c for c in cats if c not in not_applicable]
        base = estimate_budget(region, budget, budget_type, period_months,
                               household_size, extra_pct=extra_pct,
                               categories=effective_cats if effective_cats else None)
        if "error" in base:
            return base
        level_results[name] = {
            "categories": effective_cats,
            "cost": base["estimated_total"],
            "latest_month": base["latest_month"],
        }

    # ── All-items full-period cost (single source for per-category expected) ─
    all_items = estimate_budget(region, budget, budget_type, period_months,
                                household_size, extra_pct=extra_pct,
                                categories=None)
    if "error" in all_items:
        return all_items
    all_items_total = all_items["estimated_total"]

    # ── Allocations (split mode) ──────────────────────────────────────────
    allocations = dict(allocations or {})
    planned_full = {}  # category -> full-period planned amount
    for cat, amount in allocations.items():
        if cat in not_applicable:
            continue
        amt = float(amount) if amount is not None else 0.0
        planned_full[cat] = amt * period_months if budget_type == "Per month" else amt
    allocated_total = sum(planned_full.values())
    effective_budget = max(budget_total, allocated_total)
    left_to_allocate = effective_budget - allocated_total
    budget_raised = allocated_total > budget_total

    # ── Levels against the effective budget ───────────────────────────────
    levels_out = {}
    for name in LEVEL_NAMES:
        lr = level_results[name]
        cost = lr["cost"]
        gap = max(0.0, cost - effective_budget)
        covered = min(100.0, effective_budget / cost * 100.0) if cost else 0.0
        levels_out[name] = {
            "cost": cost,
            "gap": gap,
            "covered": covered,
            "reached": effective_budget >= cost,
            "cat_rows": _level_category_rows(cost, lr["categories"]),
        }

    reached_names = [n for n in LEVEL_NAMES if levels_out[n]["reached"]]
    level_reached = reached_names[-1] if reached_names else "Below essentials"

    tight = False
    if level_reached != "Below essentials":
        margin = levels_out[level_reached]["cost"] - effective_budget
        tight = 0 <= margin < 0.10 * levels_out[level_reached]["cost"]

    next_level = None
    next_gap_full = 0.0
    next_gap_per_month = 0.0
    # Below essentials, the next level to reach is the first one.
    idx = LEVEL_NAMES.index(level_reached) + 1 if level_reached in LEVEL_NAMES else 0
    if idx < len(LEVEL_NAMES):
        next_level = LEVEL_NAMES[idx]
        next_gap_full = max(0.0, levels_out[next_level]["cost"] - effective_budget)
        next_gap_per_month = next_gap_full / period_months if period_months else 0.0

    # ── Per-category check (split mode only) ──────────────────────────────
    per_category = None
    count_covered = 0
    if allocations:
        report_cats = [c for c in ESSENTIALS if c not in not_applicable] + added_categories
        rows = []
        for cat in report_cats:
            weight = CATEGORY_SHARE_WEIGHTS.get(cat, 0.0)
            expected = all_items_total * (weight / 100.0)
            planned = planned_full.get(cat, 0.0)
            if cat in not_applicable:
                status = "N/A"
                ratio = None
            elif expected <= 0:
                status = "N/A"
                ratio = 0.0
            else:
                ratio = planned / expected
                if ratio >= RATIO_ENOUGH:
                    status = "Enough"
                elif ratio >= RATIO_TIGHT:
                    status = "Tight"
                else:
                    status = "Short"
            if status == "Enough":
                count_covered += 1
            rows.append({
                "category": cat,
                "label": _category_label_for_item(cat),
                "expected": expected,
                "planned": planned,
                "ratio": ratio,
                "status": status,
            })
        per_category = {
            "rows": rows,
            "allocated_total": allocated_total,
            "left_to_allocate": left_to_allocate,
            "count_covered": count_covered,
        }

    # ── Cost drivers: top 3 categories by cost within BASIC ───────────────
    essential_rows = sorted(
        levels_out["ESSENTIALS"]["cat_rows"],
        key=lambda r: r["expected_cost"], reverse=True,
    )
    cost_drivers = essential_rows[:3]

    # ── Recommended plan ──────────────────────────────────────────────────
    ref_extras = added_categories if added_categories else list(EXTRAS)
    essential_cats = [c for c in ESSENTIALS if c not in not_applicable]
    E = sum(all_items_total * (CATEGORY_SHARE_WEIGHTS.get(c, 0.0) / 100.0)
            for c in essential_cats)
    B = effective_budget
    plan_categories = []
    savings = 0.0
    cut = []
    if B < E:
        share = B / E if E else 0.0
        for cat in essential_cats:
            expected = all_items_total * (CATEGORY_SHARE_WEIGHTS.get(cat, 0.0) / 100.0)
            suggested = expected * share
            change = (suggested - planned_full.get(cat, 0.0)) if allocations else None
            plan_categories.append({
                "category": cat, "label": _category_label_for_item(cat),
                "expected": expected, "suggested": suggested, "change": change,
            })
        for cat in ref_extras:
            expected = all_items_total * (CATEGORY_SHARE_WEIGHTS.get(cat, 0.0) / 100.0)
            change = (0.0 - planned_full.get(cat, 0.0)) if allocations else None
            plan_categories.append({
                "category": cat, "label": _category_label_for_item(cat),
                "expected": expected, "suggested": 0.0, "change": change,
            })
            cut.append({"category": cat, "label": _category_label_for_item(cat),
                        "amount": planned_full.get(cat, 0.0) if allocations else expected})
    else:
        remainder = B - E
        extra_expected = {c: all_items_total * (CATEGORY_SHARE_WEIGHTS.get(c, 0.0) / 100.0)
                          for c in ref_extras}
        extra_total = sum(extra_expected.values())
        remaining = remainder
        for cat in essential_cats:
            expected = all_items_total * (CATEGORY_SHARE_WEIGHTS.get(cat, 0.0) / 100.0)
            change = (expected - planned_full.get(cat, 0.0)) if allocations else None
            plan_categories.append({
                "category": cat, "label": _category_label_for_item(cat),
                "expected": expected, "suggested": expected, "change": change,
            })
        # Split remainder among extras proportional to expected, capped at expected.
        if extra_total > 0:
            for cat in ref_extras:
                proposed = remainder * (extra_expected[cat] / extra_total)
                suggested = min(proposed, extra_expected[cat])
                remaining -= suggested
                change = (suggested - planned_full.get(cat, 0.0)) if allocations else None
                plan_categories.append({
                    "category": cat, "label": _category_label_for_item(cat),
                    "expected": extra_expected[cat], "suggested": suggested, "change": change,
                })
        savings = remaining

    recommended_plan = {
        "categories": plan_categories,
        "savings": savings,
        "cut": cut,
    }

    # ── Cut list ──────────────────────────────────────────────────────────
    essentials_short = effective_budget < E
    extras_have_money = allocations and any(planned_full.get(c, 0.0) > 0 for c in added_categories)
    any_essential_short_or_tight = allocations and any(
        r["category"] in essential_cats and r["status"] in ("Short", "Tight")
        for r in per_category["rows"]) if per_category else False
    show_cut = essentials_short or (allocations and any_essential_short_or_tight and extras_have_money)
    cut_list = []
    if show_cut:
        if allocations:
            candidates = [c for c in NON_ESSENTIAL_CUT_ORDER if c in added_categories]
            for cat in candidates:
                amt = planned_full.get(cat, 0.0)
                if amt > 0:
                    cut_list.append({
                        "category": cat, "label": _category_label_for_item(cat),
                        "amount": amt,
                    })
        else:
            for cat in NON_ESSENTIAL_CUT_ORDER:
                expected = all_items_total * (CATEGORY_SHARE_WEIGHTS.get(cat, 0.0) / 100.0)
                cut_list.append({
                    "category": cat, "label": _category_label_for_item(cat),
                    "amount": expected,
                })

    # ── Reallocation moves (split mode only) ──────────────────────────────
    reallocation_moves = None
    if allocations and per_category:
        shortfalls = []
        for r in per_category["rows"]:
            if r["category"] in essential_cats and r["status"] in ("Short", "Tight"):
                need = r["expected"] - r["planned"]
                if need > 0:
                    shortfalls.append((r["category"], need))
        shortfalls.sort(key=lambda x: -x[1])
        total_shortfall = sum(n for _, n in shortfalls)
        # Sources: extras' allocations (cut order), then over-funded categories.
        sources = []
        for cat in NON_ESSENTIAL_CUT_ORDER:
            if cat in added_categories and planned_full.get(cat, 0.0) > 0:
                sources.append([cat, planned_full[cat]])
        for cat, planned in planned_full.items():
            expected = all_items_total * (CATEGORY_SHARE_WEIGHTS.get(cat, 0.0) / 100.0)
            surplus = planned - expected
            if surplus > 0:
                sources.append([cat, surplus])
        total_sources = sum(a for _, a in sources)
        moves = []
        source_pool = sources[:]
        for to_cat, need in shortfalls:
            still_need = need
            i = 0
            while still_need > 0 and i < len(source_pool):
                from_cat, avail = source_pool[i]
                if from_cat == to_cat or avail <= 0:
                    i += 1
                    continue
                take = min(still_need, avail)
                moves.append({"from": from_cat, "to": to_cat, "amount": take})
                source_pool[i] = [from_cat, avail - take]
                still_need -= take
                if len(moves) >= 5:
                    break
                i += 1
            if len(moves) >= 5:
                break
        remaining_shortfall = max(0.0, total_shortfall - total_sources)
        reallocation_moves = {
            "moves": moves,
            "total_shortfall": total_shortfall,
            "total_sources": total_sources,
            "remaining_shortfall": remaining_shortfall,
        }

    # ── 3-month price outlook (always months 1-3) ─────────────────────────
    outlook = None
    try:
        outlook_level_name = level_reached if level_reached in LEVEL_NAMES else "ESSENTIALS"
        outlook_cats = level_results[outlook_level_name]["categories"]
        # Monthly budget: per-month type -> budget; full-period -> budget / duration.
        monthly_budget = budget_total / period_months if period_months else budget_total
        base3 = estimate_budget(region, 1.0, "Full period", 3, household_size,
                                extra_pct=extra_pct, categories=outlook_cats)
        basic3 = estimate_budget(region, 1.0, "Full period", 3, household_size,
                                 extra_pct=extra_pct, categories=ESSENTIALS)
        outlook = []
        first_gap_month = None
        for m in range(3):
            level_cost_m = base3["monthly_costs"][m]
            basic_cost_m = basic3["monthly_costs"][m]
            gap_m = max(0.0, level_cost_m - monthly_budget)
            outlook.append({
                "month": m + 1,
                "basic_cost": basic_cost_m,
                "level_cost": level_cost_m,
                "monthly_budget": monthly_budget,
                "gap": gap_m,
            })
            if first_gap_month is None and gap_m > 0:
                first_gap_month = m + 1
        gap_change_m1_to_m3 = outlook[2]["gap"] - outlook[0]["gap"]
    except Exception:
        outlook = None
        gap_change_m1_to_m3 = 0.0
        first_gap_month = None
        monthly_budget = budget_total / period_months if period_months else budget_total

    latest_month = level_results["ESSENTIALS"]["latest_month"]

    return {
        "region": region,
        "cpi_region": base["cpi_region"],
        "used_national_fies": base.get("used_national_fies", False),
        "budget_total": budget_total,
        "effective_budget": effective_budget,
        "allocated_total": allocated_total,
        "left_to_allocate": left_to_allocate,
        "budget_raised": budget_raised,
        "period_months": period_months,
        "latest_month": latest_month,
        "extra_pct": float(extra_pct),
        "levels": levels_out,
        "level_reached": level_reached,
        "tight": tight,
        "next_level": next_level,
        "next_gap_full": next_gap_full,
        "next_gap_per_month": next_gap_per_month,
        "cost_drivers": cost_drivers,
        "per_category": per_category,
        "count_covered": count_covered,
        "recommended_plan": recommended_plan,
        "cut_list": cut_list,
        "reallocation_moves": reallocation_moves,
        "outlook": outlook,
        "monthly_budget": monthly_budget,
        "gap_change_m1_to_m3": gap_change_m1_to_m3,
        "first_gap_month": first_gap_month,
        "planned_full": planned_full,
    }




def summary_headline(result, split):
    """Pure helper: return (headline, support_line) for the summary card.

    No st.* calls; safe to invoke from tests.
    """
    level_reached = result["level_reached"]
    tight = result["tight"]
    next_level = result["next_level"]
    next_gap_full = result["next_gap_full"]
    next_gap_per_month = result["next_gap_per_month"]
    levels = result["levels"]
    essentials_covered = levels["ESSENTIALS"]["covered"]
    period = result["period_months"]

    level_phrase = {
        "Below essentials": "below essentials",
        "ESSENTIALS": "essentials but not everything",
        "EVERYTHING": "essentials and typical extras",
    }.get(level_reached, "below essentials")

    def _money(v):
        return "₱{:,.0f}".format(float(v))

    if not split:
        if level_reached == "Below essentials":
            headline = "Your budget covers {:.0f}% of essential costs.".format(essentials_covered)
            support = ("Add about {} more per month "
                       "({} over the {}-month plan) "
                       "to cover essentials.").format(
                           _money(next_gap_per_month), _money(next_gap_full), period)
        elif level_reached == "ESSENTIALS":
            headline = ("Your budget covers essentials, with little margin." if tight
                        else "Your budget covers essentials but not everything.")
            if next_level is not None:
                support = ("Add about {} more per month "
                           "({} over the {}-month plan) "
                           "to cover everything.").format(
                               _money(next_gap_per_month), _money(next_gap_full), period)
            else:
                support = "Your budget covers essentials."
        else:
            headline = "Your budget covers essentials and typical extras."
            support = "You're fully covered across essentials and typical extras."
        return headline, support

    # Split mode.
    per_category = result.get("per_category") or {}
    rows = per_category.get("rows", [])
    short = [r for r in rows if r["status"] in ("Short", "Tight")]
    if short:
        names = [r["label"] for r in short[:3]]
        extra = len(short) - 3
        if extra > 0:
            names.append("and {} more".format(extra))
        headline = ("Your total covers " + level_phrase +
                    ", but your split leaves " + ", ".join(names) + " short.")
        support = ("Add about {} more per month "
                   "({} over the {}-month plan) "
                   "to cover the short essentials.").format(
                       _money(next_gap_per_month), _money(next_gap_full), period)
    else:
        headline = "Your split covers all essentials."
        if level_reached == "Below essentials":
            support = ("Your split covers all essentials, but your total budget "
                       "covers only {:.0f}% of essential costs.").format(essentials_covered)
        elif tight:
            support = ("Your split covers all essentials, with little margin to reach "
                       "everything.")
        else:
            support = "Your split covers all essentials."
    return headline, support


def needs_attention(result):
    """Pure helper: Short/Tight categories only (split mode).

    Returns list of dicts with label, expected, planned, shortfall.
    No st.* calls; safe to invoke from tests.
    """
    per_category = result.get("per_category") or {}
    out = []
    for r in per_category.get("rows", []):
        if r["status"] in ("Short", "Tight"):
            out.append({
                "label": r["label"],
                "expected": r["expected"],
                "planned": r["planned"],
                "shortfall": max(0.0, r["expected"] - r["planned"]),
            })
    return out


def status_banner(result, split):
    """Pure helper: return (tone, headline, support) for the status banner.

    tone in {"good", "tight", "short"}. No st.* calls; safe to invoke from tests.
    Headline never equals support.
    """
    level_reached = result["level_reached"]
    tight = result["tight"]
    next_level = result["next_level"]
    next_gap_full = result["next_gap_full"]
    next_gap_per_month = result["next_gap_per_month"]
    levels = result["levels"]
    essentials_covered = levels["ESSENTIALS"]["covered"]
    essentials_cost = levels["ESSENTIALS"]["cost"]
    budget_total = result["budget_total"]
    period = result["period_months"]

    def _money(v):
        return "₱{:,.0f}".format(float(v))

    # e.g. "₱1,801 per month (₱5,402 over the 3-month plan)"
    add_amount = "{} per month".format(_money(next_gap_per_month))
    if period > 1:
        add_amount += " ({} over the {}-month plan)".format(_money(next_gap_full), period)

    if not split:
        if level_reached == "Below essentials":
            tone = "short"
            headline = "Short by {} on essentials".format(_money(max(0.0, essentials_cost - budget_total)))
            support = ("Your budget covers {:.0f}% of essential costs. "
                       "Add about {} to cover essentials.").format(
                           essentials_covered, add_amount)
        elif level_reached == "ESSENTIALS" and tight:
            tone = "tight"
            headline = "Covers essentials, but only just"
            margin = essentials_cost - budget_total
            support = ("Margin is only {}. Add about {} to cover everything."
                       "").format(_money(max(0.0, margin)),
                                  add_amount)
        elif level_reached == "ESSENTIALS":
            tone = "good"
            headline = "Covers essentials, not everything"
            support = ("Your budget covers essentials but not everything. "
                       "Add about {} to cover everything.").format(
                           add_amount)
        else:
            tone = "good"
            headline = "Covers essentials and typical extras"
            support = "You're fully covered across essentials and typical extras."
        return tone, headline, support

    # Split mode.
    per_category = result.get("per_category") or {}
    rows = per_category.get("rows", [])
    essential_cats = {c for c in ESSENTIALS}
    short = [r for r in rows if r["category"] in essential_cats and r["status"] == "Short"]
    tight_items = [r for r in rows if r["category"] in essential_cats and r["status"] == "Tight"]
    enough = [r for r in rows if r["category"] in essential_cats and r["status"] == "Enough"]

    if budget_total < essentials_cost:
        tone = "short"
        headline = "Short by {} on essentials".format(
            _money(max(0.0, essentials_cost - budget_total)))
        support = ("Your total budget is below essential cost. "
                   "Largest shortfall: {}.".format(_money(max(0.0, essentials_cost - budget_total))))
        return tone, headline, support

    if short:
        tone = "short"
        names = [r["label"] for r in short[:3]]
        extra = len(short) - 3
        if extra > 0:
            names.append("and {} more".format(extra))
        headline = "Short on {} essentials: {}".format(len(short), ", ".join(names))
        largest = max(short, key=lambda r: r["expected"] - r["planned"])
        support = ("Largest shortfall: {} (expected {}, planned {})."
                   "").format(_money(largest["expected"] - largest["planned"]),
                              _money(largest["expected"]), _money(largest["planned"]))
        return tone, headline, support

    if tight_items and not short:
        tone = "tight"
        names = [r["label"] for r in tight_items[:3]]
        extra = len(tight_items) - 3
        if extra > 0:
            names.append("and {} more".format(extra))
        headline = "Tight on {}".format(", ".join(names))
        largest = max(tight_items, key=lambda r: r["expected"] - r["planned"])
        support = ("Smallest margin: {} (expected {}, planned {})."
                   "").format(_money(largest["expected"] - largest["planned"]),
                              _money(largest["expected"]), _money(largest["planned"]))
        return tone, headline, support

    tone = "good"
    headline = "Your split covers all essentials."
    if enough:
        support = "Every essential category is covered by your split."
    else:
        support = "Your split covers all essentials."
    return tone, headline, support



def _check_indicator(indicator):
    if indicator not in INDICATORS:
        raise ValueError(f"Unknown indicator {indicator!r}. Choose one of: {', '.join(INDICATORS)}.")


def _check_horizon(horizon):
    if horizon not in FORECAST_HORIZONS:
        raise ValueError(f"Horizon must be between 1 and 12 months, got {horizon!r}.")


def _date(value):
    return None if value is None else pd.Timestamp(value)


def _filter_dates(frame, start, end, column="date"):
    if start is not None:
        frame = frame[frame[column] >= _date(start)]
    if end is not None:
        frame = frame[frame[column] <= _date(end)]
    return frame


def _category_code(item):
    return item.split(" - ", 1)[0]


def _category_label(item):
    return CATEGORY_LABELS.get(_category_code(item), item.split(" - ", 1)[-1].capitalize())


def _rows(indicator, area=None, item=None):
    _check_indicator(indicator)
    table = sources.price_table(indicator)
    if area is not None:
        rows = table[table["area"] == area]
        if rows.empty:
            raise ValueError(f"Unknown area {area!r}. See list_areas() for valid names.")
        table = rows
    if item is not None:
        rows = table[table["item"] == item]
        if rows.empty:
            raise ValueError(f"Unknown item {item!r}. See list_categories() for valid names.")
        table = rows
    return table


def list_areas(level=None):
    if level == "region":
        return sources.regions()
    table = sources.price_table("cpi")[["area", "area_level"]].drop_duplicates()
    if level is not None:
        if level not in set(table["area_level"]):
            raise ValueError(f"Unknown level {level!r}.")
        table = table[table["area_level"] == level]
    return table["area"].tolist()


def list_categories(include_all_items=False):
    items = sorted(sources.price_table("cpi")["item"].unique())
    if not include_all_items:
        items = [i for i in items if i != ALL_ITEMS]
    return pd.DataFrame({
        "item": items,
        "code": [_category_code(i) for i in items],
        "label": ["All items" if i == ALL_ITEMS else _category_label(i) for i in items],
    })


def get_date_range(indicator="cpi"):
    dates = _rows(indicator)["date"]
    return dates.min(), dates.max()


def get_series(indicator, start=None, end=None, area=NATIONAL, item=ALL_ITEMS):
    if indicator == "purchasing_power":
        item = ALL_ITEMS
    rows = _filter_dates(_rows(indicator, area, item), start, end)
    return rows[["date", "value"]].sort_values("date").reset_index(drop=True)


def get_cpi(start=None, end=None, area=NATIONAL, item=ALL_ITEMS):
    return get_series("cpi", start, end, area, item)


def get_inflation(start=None, end=None, area=NATIONAL, item=ALL_ITEMS):
    return get_series("inflation", start, end, area, item)


def get_purchasing_power(start=None, end=None, area=NATIONAL):
    return get_series("purchasing_power", start, end, area)


def get_series_wide(indicator, start=None, end=None, areas=None, items=None):
    areas = areas or [NATIONAL]
    items = items or [ALL_ITEMS]
    if len(areas) > 1 and len(items) > 1:
        raise ValueError("Compare several areas or several items, not both.")
    frames = {}
    for area in areas:
        for item in items:
            key = area if len(areas) > 1 else (item if len(items) > 1 else area)
            frames[key] = get_series(indicator, start, end, area, item).set_index("date")["value"]
    return pd.DataFrame(frames)


def get_period_stats(indicator, start=None, end=None, area=NATIONAL, item=ALL_ITEMS):
    series = get_series(indicator, start, end, area, item)
    if series.empty:
        raise ValueError("No data in the selected period.")
    values = series.set_index("date")["value"]
    first, last = values.iloc[0], values.iloc[-1]
    return {
        "indicator": indicator,
        "start": values.index[0],
        "end": values.index[-1],
        "months": len(values),
        "highest": {"value": values.max(), "date": values.idxmax()},
        "lowest": {"value": values.min(), "date": values.idxmin()},
        "average": values.mean(),
        "first": first,
        "last": last,
        "change": round(last - first, 6),
        "percent_change": (last / first - 1) * 100 if first else None,
    }


def get_latest(area=NATIONAL):
    out = {}
    for indicator in INDICATORS:
        values = get_series(indicator, area=area).set_index("date")["value"]
        latest, previous = values.iloc[-1], values.iloc[-2]
        out[indicator] = {
            "date": values.index[-1],
            "value": latest,
            "previous": previous,
            "change": round(latest - previous, 6),
        }
    return out


def _latest_complete_month(rows, column, expected, date=None):
    """Latest month, on or before `date`, in which `rows` has all `expected` values of `column`.

    Admin users can add a month one area/category at a time, so the newest month
    may be only partly filled. Rankings across categories or regions fall back
    to the latest complete month instead of showing a half-empty ranking.
    """
    present = rows[rows[column].isin(expected)].groupby("date")[column].nunique()
    complete = present[present == len(set(expected))]
    if date is not None:
        complete = complete[complete.index <= date]
    return complete.index.max() if not complete.empty else date


def get_category_comparison(indicator="inflation", date=None, area=NATIONAL):
    rows = _rows(indicator, area)
    date = _date(date) if date is not None else rows["date"].max()
    date = _latest_complete_month(rows, "item", rows["item"].unique(), date)
    month = rows[rows["date"] == date]
    if month.empty:
        raise ValueError(f"No {indicator} data for {date:%B %Y}.")

    all_items = month.loc[month["item"] == ALL_ITEMS, "value"]
    groups = month[month["item"] != ALL_ITEMS].sort_values("value", ascending=False)
    out = pd.DataFrame({
        "rank": range(1, len(groups) + 1),
        "item": groups["item"].values,
        "code": [_category_code(i) for i in groups["item"]],
        "label": [_category_label(i) for i in groups["item"]],
        "value": groups["value"].values,
    })
    out.attrs.update({"date": date, "indicator": indicator, "area": area,
                      "all_items": all_items.iloc[0] if not all_items.empty else None})
    return out


def get_top_category(date=None, area=NATIONAL):
    ranking = get_category_comparison("inflation", date, area)
    top = ranking.iloc[0]
    return {
        "date": ranking.attrs["date"],
        "item": top["item"],
        "label": top["label"],
        "inflation": top["value"],
        "all_items_inflation": ranking.attrs["all_items"],
    }


def get_regional_comparison(indicator="inflation", date=None, item=ALL_ITEMS, regions=None):
    rows = _rows(indicator, item=ALL_ITEMS if indicator == "purchasing_power" else item)
    date = _date(date) if date is not None else rows["date"].max()

    regions = regions or sources.regions()
    unknown = set(regions) - set(sources.regions())
    if unknown:
        raise ValueError(f"Unknown region(s): {', '.join(sorted(unknown))}.")

    date = _latest_complete_month(rows, "area", [NATIONAL] + list(regions), date)
    month = rows[rows["date"] == date]
    if month.empty:
        raise ValueError(f"No {indicator} data for {date:%B %Y}.")

    national = month.loc[month["area"] == NATIONAL, "value"].iloc[0]
    regional = month[month["area"].isin(regions)].sort_values("value", ascending=False)
    out = pd.DataFrame({
        "rank": range(1, len(regional) + 1),
        "region": regional["area"].values,
        "value": regional["value"].values,
        "difference_from_national": regional["value"].values - national,
    })
    out.attrs.update({"date": date, "indicator": indicator, "national": national})
    return out


def get_fies(areas=None, deciles=None, level=None):
    table = sources.fies_table()
    if level is not None:
        table = table[table["area_level"] == level]
    if areas is not None:
        unknown = set(areas) - set(table["area"])
        if unknown:
            raise ValueError(f"Unknown FIES area(s): {', '.join(sorted(unknown))}.")
        table = table[table["area"].isin(areas)]
    if deciles is not None:
        table = table[table["decile"].isin(deciles)]
    table = table.assign(savings_rate=table["savings"] / table["income"] * 100)
    return table.sort_values(["area", "decile"]).reset_index(drop=True)


def get_fies_by_decile(area=NATIONAL):
    return get_fies(areas=[area]).reset_index(drop=True)


def get_fies_by_region(decile="All Income Groups"):
    table = get_fies(level="region", deciles=[decile])
    order = {name: i for i, name in enumerate(sources.regions())}
    return table.sort_values("area", key=lambda s: s.map(order)).reset_index(drop=True)


def get_final_model():
    return sources.model_info()["final_model"]


def get_model_info():
    return sources.model_info()


def get_forecast(variable="cpi", horizon=12, model=None, area="PHILIPPINES"):
    _check_indicator(variable)
    _check_horizon(horizon)
    table = sources.forecasts_table(area)
    if model is None:
        rows = table[table["is_selected"]]
    else:
        rows = table[table["model"] == model]
        if rows.empty:
            raise ValueError(f"Unknown model {model!r}. Choose one of: {', '.join(table['model'].unique())}.")
    rows = rows[(rows["variable"] == variable) & (rows["step"] <= horizon)]
    return rows[["date", "step", "forecast", "lower", "upper"]].sort_values("step").reset_index(drop=True)


def get_forecast_origin(variable="cpi", area="PHILIPPINES"):
    """Return the latest origin date from the forecast CSV for a variable.

    Used to detect staleness: if the origin is older than the latest month in
    the database, the forecasts are based on outdated data.
    """
    table = sources.forecasts_table(area)
    rows = table[table["variable"] == variable]
    if rows.empty or "origin" not in table.columns:
        return None
    return pd.Timestamp(rows["origin"].max())


def get_next_month_forecast(variable="cpi", area="PHILIPPINES"):
    row = get_forecast(variable, horizon=1, area=area).iloc[0]
    info = get_model_info(area)
    return {"date": row["date"], "forecast": row["forecast"], "lower": row["lower"],
            "upper": row["upper"], "model": info["final_model"]}


def get_model_metrics(variable=None, evaluation="pooled", period=None, area="PHILIPPINES"):
    if evaluation not in EVALUATIONS:
        raise ValueError(f"Unknown evaluation {evaluation!r}. Choose one of: {', '.join(EVALUATIONS)}.")
    table = sources.metrics_table(area)
    rows = table[table["evaluation"] == evaluation]
    if variable is not None:
        _check_indicator(variable)
        rows = rows[rows["variable"] == variable]
    if period is not None:
        rows = rows[rows["period"] == period]
        if rows.empty:
            raise ValueError(f"Unknown period {period!r} for evaluation {evaluation!r}.")
    eligible = set(sources.model_info()["selection"]["eligible_models"])
    rows = rows.assign(in_proposal=rows["model"].isin(eligible))
    return rows[["model", "variable", "period", "mae", "rmse", "mape", "n_months",
                 "is_selected_model", "in_proposal"]].reset_index(drop=True)


def get_test_predictions(variable="cpi", evaluation="main_test", model=None, area="PHILIPPINES"):
    _check_indicator(variable)
    if evaluation not in ("main_test", "rolling_origin"):
        raise ValueError("evaluation must be 'main_test' or 'rolling_origin'.")
    table = sources.test_predictions_table(area)
    rows = table[(table["evaluation"] == evaluation) & (table["variable"] == variable)]
    if model is not None:
        rows = rows[rows["model"] == model]
    return rows[["origin", "model", "date", "step", "forecast", "lower", "upper", "actual", "error"]].reset_index(drop=True)


def get_error_by_step(variable="cpi", model=None, area="PHILIPPINES"):
    _check_indicator(variable)
    table = sources.error_by_step_table(area)
    rows = table[table["variable"] == variable]
    if model is not None:
        rows = rows[rows["model"] == model]
    return rows[["model", "step", "mae"]].reset_index(drop=True)


# Inflation early-warning thresholds (Bangko Sentral ng Pilipinas target range: 2–4%).
INFLATION_TARGET_LOW = 2.0
INFLATION_TARGET_HIGH = 4.0

AVG_HOUSEHOLD_SIZE = 4


def get_model_info(area="PHILIPPINES"):
    info = sources.model_info()
    areas = info.get("areas", {})
    if area in areas:
        return areas[area]
    return info


def get_final_model(area="PHILIPPINES"):
    return sources.model_info()["areas"][area]["final_model"]


def get_model_wins_summary():
    info = sources.model_info()
    return info.get("model_wins_summary", {})


def get_early_warning(area="PHILIPPINES", horizon=3):
    """Classify expected inflation over the next horizon months.

    Thresholds: below_target < 2%, within_target 2–4%, above_target > 4%
    (Bangko Sentral ng Pilipinas inflation target range).
    """
    forecast = get_forecast("inflation", horizon=horizon, area=area)
    if forecast.empty:
        return {"area": area, "status": "no_data", "mean_inflation": None,
                "months": [], "thresholds": (config.INFLATION_TARGET_LOW, config.INFLATION_TARGET_HIGH)}
    values = forecast["forecast"].tolist()
    mean_inflation = float(np.mean(values))
    low, high = INFLATION_TARGET_LOW, INFLATION_TARGET_HIGH
    if mean_inflation > high:
        status = "above_target"
    elif mean_inflation >= low:
        status = "within_target"
    else:
        status = "below_target"
    return {
        "area": area,
        "status": status,
        "mean_inflation": mean_inflation,
        "months": [{"date": str(r.date.date()), "inflation": float(r.forecast)} for r in forecast.itertuples()],
        "thresholds": (low, high),
    }


def get_regions_to_watch(horizon=3):
    """Rank regions by expected inflation over the next horizon months."""
    rows = []
    for area in [NATIONAL] + list_areas("region"):
        try:
            ew = get_early_warning(area, horizon)
            if ew["status"] != "no_data":
                rows.append({"area": area, "mean_inflation": ew["mean_inflation"],
                             "status": ew["status"]})
        except Exception:
            continue
    rows.sort(key=lambda r: r["mean_inflation"] or -1, reverse=True)
    return rows


def estimate_budget(region, budget, budget_type, period_months, household_size,
                    extra_pct=5.0, categories=None):
    """Estimate whether a budget covers household costs for 1-3 months.

    Returns a dict with the verdict, monthly cost series, totals, gap, runway,
    and notes about data sources used. Never raises; returns an ``error`` key
    when required data is missing.

    Verdict rule (interval-based, replaces hardcoded 1.10 / 0.90 ratios):
      Comfortable if budget covers even the upper 95% forecast cost bound.
      Tight if budget covers the expected cost but not the upper bound.
      Short if budget does not cover the expected cost.

    Household size scaling is an assumption and limitation: FIES gives
    per-family, not per-person, costs.

    Parameters
    ----------
    categories : list[str] or None
        Price-table item strings (e.g. ``"01 - FOOD AND NON-ALCOHOLIC
        BEVERAGES"``) to scope the cost to. When ``None`` (default), the cost
        covers all items (current behaviour). When provided, only the selected
        categories' share of total expenditure is counted, using
        ``CATEGORY_SHARE_WEIGHTS``.
    """
    if budget is None or budget <= 0:
        return {"error": "Please enter a budget greater than zero."}

    # ── Household spending (FIES 2023) ──────────────────────────────
    # FIES 2023 has no row for some CPI areas (e.g. Areas Outside NCR), so
    # those use the national figure instead.
    fies_region = region if region in set(sources.fies_table()["area"]) else NATIONAL
    fies = get_fies_by_decile(area=fies_region)
    fies_all = fies[fies["decile"] == "All Income Groups"]
    used_national_fies = fies_region != region
    if fies_all.empty and fies_region != NATIONAL:
        fies_all = get_fies_by_decile(area=NATIONAL)
        fies_all = fies_all[fies_all["decile"] == "All Income Groups"]
        used_national_fies = True
    if fies_all.empty:
        return {"error": "Household spending data (FIES 2023) is not available."}
    annual_expenditure = float(fies_all["expenditure"].iloc[0])  # thousand pesos
    monthly_base = annual_expenditure * 1000.0 / 12.0  # pesos per month

    # ── CPI adjustment ──────────────────────────────────────────────
    cpi_series = get_series("cpi", None, None, area=region)
    cpi_region = region
    if cpi_series.empty:
        cpi_series = get_series("cpi", None, None, area=NATIONAL)
        cpi_region = NATIONAL
    if cpi_series.empty:
        return {"error": "CPI data is not available."}

    latest = cpi_series["date"].max()
    cpi_latest = float(cpi_series[cpi_series["date"] == latest]["value"].iloc[0])

    fies_cpi = cpi_series[cpi_series["date"].dt.year == sources.FIES_YEAR]
    if fies_cpi.empty:
        cpi_fies = cpi_latest
    else:
        cpi_fies = float(fies_cpi[fies_cpi["date"] == fies_cpi["date"].max()]["value"].iloc[0])
    cpi_growth = cpi_latest / cpi_fies if cpi_fies else 1.0

    monthly_cost = monthly_base * cpi_growth

    # ── Household size ──────────────────────────────────────────────
    size_factor = float(household_size) / float(AVG_HOUSEHOLD_SIZE)
    monthly_cost *= size_factor

    # ── Forecast for months 2 and 3 (expected + upper 95% bound) ────
    forecast = get_forecast("cpi", horizon=period_months, area=region)
    monthly_costs = []
    monthly_costs_upper = []
    for m in range(1, period_months + 1):
        if m == 1:
            cpi_m = cpi_latest
            cpi_m_upper = cpi_latest
        else:
            row = forecast[forecast["step"] == m - 1]
            if not row.empty:
                cpi_m = float(row["forecast"].iloc[0])
                cpi_m_upper = float(row["upper"].iloc[0])
            else:
                cpi_m = cpi_latest
                cpi_m_upper = cpi_latest
        monthly_costs.append(monthly_cost * (cpi_m / cpi_latest))
        monthly_costs_upper.append(monthly_cost * (cpi_m_upper / cpi_latest))

    # Apply extra price-rise what-if.
    extra_factor = 1.0 + float(extra_pct) / 100.0
    monthly_costs = [c * extra_factor for c in monthly_costs]
    monthly_costs_upper = [c * extra_factor for c in monthly_costs_upper]

    # Scope to selected categories (share of total household expenditure).
    # FIES reports a single total; per-category costs are estimated via
    # CATEGORY_SHARE_WEIGHTS (assumed shares, not PSA figures).
    if categories is not None:
        scale = sum(CATEGORY_SHARE_WEIGHTS.get(c, 0.0) for c in categories) / 100.0
        monthly_costs = [c * scale for c in monthly_costs]
        monthly_costs_upper = [c * scale for c in monthly_costs_upper]
        selected_categories = list(categories)
    else:
        scale = 1.0
        selected_categories = None

    estimated_total = sum(monthly_costs)
    estimated_total_upper = sum(monthly_costs_upper)
    monthly_avg = estimated_total / period_months if period_months else 0

    # ── Budget comparison ───────────────────────────────────────────
    if budget_type == "Per month":
        budget_total = float(budget) * period_months
    else:
        budget_total = float(budget)

    gap = budget_total - estimated_total
    runway = budget_total / monthly_avg if monthly_avg else 0

    if budget_total >= estimated_total_upper:
        verdict_label = "Comfortable"
        verdict_color = "#1F6B4A"
    elif budget_total >= estimated_total:
        verdict_label = "Tight"
        verdict_color = "#F0A92E"
    else:
        verdict_label = "Short"
        verdict_color = "#E4572E"

    min_comfortable_total = estimated_total_upper
    if budget_type == "Per month":
        min_comfortable_monthly = min_comfortable_total / period_months
    else:
        min_comfortable_monthly = min_comfortable_total

    # First month the budget runs short.
    remaining = budget_total
    first_short_month = None
    for m in range(period_months):
        if remaining >= monthly_costs[m]:
            remaining -= monthly_costs[m]
        else:
            first_short_month = m + 1
            break

    return {
        "region": region,
        "cpi_region": cpi_region,
        "used_national_fies": used_national_fies,
        "annual_expenditure": annual_expenditure,
        "monthly_base": monthly_base,
        "cpi_growth": cpi_growth,
        "size_factor": size_factor,
        "monthly_costs": monthly_costs,
        "monthly_costs_upper": monthly_costs_upper,
        "estimated_total": estimated_total,
        "estimated_total_upper": estimated_total_upper,
        "monthly_avg": monthly_avg,
        "budget_total": budget_total,
        "gap": gap,
        "runway": runway,
        "verdict_label": verdict_label,
        "verdict_color": verdict_color,
        "period_months": period_months,
        "latest_month": latest,
        "extra_pct": float(extra_pct),
        "min_comfortable_total": min_comfortable_total,
        "min_comfortable_monthly": min_comfortable_monthly,
        "first_short_month": first_short_month,
        "selected_categories": selected_categories,
        "category_scale": scale,
    }




