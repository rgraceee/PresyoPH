"""Tests for the Admin Dashboard's calculations, validation and password handling.

These only read from presyoph_db; they never write to it.
"""

import tomllib

import pandas as pd

from app.ui import auth
from backend import admin_records as ar

NATIONAL = "PHILIPPINES"


def _ids():
    areas, categories = ar.areas(), ar.categories()
    area_id = int(areas.loc[areas["name"] == NATIONAL, "area_id"].iloc[0])
    category_id = int(categories.loc[categories["name"] == ar.ALL_ITEMS, "category_id"].iloc[0])
    return area_id, category_id


def test_dropdowns_cover_the_dataset():
    assert len(ar.areas()) == 120
    assert ar.areas()["name"].iloc[0] == NATIONAL
    assert len(ar.categories()) == 14


def test_calculation_reproduces_psa_values():
    area_id, category_id = _ids()
    history = ar.cpi_history(area_id, category_id)
    latest = history.index.max()
    result = ar.calculate(area_id, category_id, latest, history[latest], history)
    published_inflation = (history[latest] / history[latest - pd.DateOffset(years=1)] - 1) * 100
    assert result["purchasing_power"] == round(100 / history[latest], 2)
    assert result["inflation"] == round(published_inflation, 1)


def test_missing_previous_year_gives_no_inflation():
    history = pd.Series([100.0], index=pd.to_datetime(["2026-11-01"]))
    result = ar.calculate(1, 1, "2026-12-01", 101.0, history=history)
    assert result["inflation"] is None
    assert result["purchasing_power"] == 0.99


def test_zero_previous_cpi_is_not_divided_by():
    history = pd.Series([0.0], index=pd.to_datetime(["2025-12-01"]))
    assert ar.calculate(1, 1, "2026-12-01", 101.0, history=history)["inflation"] is None


def test_validation_rejects_duplicates_gaps_and_bad_values():
    area_id, category_id = _ids()
    latest = ar.cpi_history(area_id, category_id).index.max()
    nxt = latest + pd.offsets.MonthBegin(1)
    after_gap = nxt + pd.offsets.MonthBegin(2)
    assert ar.validate_new(area_id, category_id, latest.year, latest.month, 130) != []
    assert ar.validate_new(area_id, category_id, after_gap.year, after_gap.month, 130) != []
    assert ar.validate_new(area_id, category_id, nxt.year, nxt.month, 0) != []
    assert ar.validate_new(area_id, category_id, nxt.year, nxt.month, 140) == []


def test_password_hashing():
    stored = auth.hash_password("correct horse battery")
    assert stored.startswith("pbkdf2_sha256$")
    assert "correct horse battery" not in stored
    assert auth.verify_password("correct horse battery", stored)
    assert not auth.verify_password("wrong", stored)
    assert not auth.verify_password("anything", "not-a-hash")


def test_adding_an_admin_keeps_other_secrets(tmp_path):
    path = tmp_path / "secrets.toml"
    path.write_text('[other]\nkey = "keep me"\n', encoding="utf-8")
    auth._write_user("admin", auth.hash_password("first"), path)
    auth._write_user("juan.cruz", auth.hash_password("second"), path)
    auth._write_user("admin", auth.hash_password("changed"), path)
    saved = tomllib.loads(path.read_text(encoding="utf-8"))
    assert saved["other"] == {"key": "keep me"}
    assert set(saved["admin_users"]) == {"admin", "juan.cruz"}
    assert auth.verify_password("changed", saved["admin_users"]["admin"])


def _result(cpi, last_cpi, inflation=5.0, last_inflation=5.0):
    return {"cpi": cpi, "purchasing_power": round(100 / cpi, 2), "inflation": inflation,
            "previous_date": pd.Timestamp("2025-12-01"), "last_month_date": pd.Timestamp("2026-11-01"),
            "last_month_cpi": last_cpi, "last_month_purchasing_power": round(100 / last_cpi, 2),
            "last_month_inflation": last_inflation}


def test_comparison_with_last_month():
    from app.ui.admin_ui import comparison_notes

    up = comparison_notes(_result(150.0, 140.0, inflation=6.0, last_inflation=5.0))
    assert up["cpi"][1] == "worse" and "Prices went up" in up["cpi"][0]
    assert up["purchasing_power"][1] == "worse" and "buys less" in up["purchasing_power"][0]
    assert up["inflation"][1] == "worse" and "rising faster" in up["inflation"][0]
    assert up["warning"] is not None                      # 7.1% in one month

    small = comparison_notes(_result(140.5, 140.0, inflation=4.0, last_inflation=5.0))
    assert small["warning"] is None
    assert small["inflation"][1] == "better" and "more slowly" in small["inflation"][0]

    deflation = comparison_notes(_result(139.0, 140.0, inflation=-0.5, last_inflation=0.4))
    assert "lower than a year ago" in deflation["inflation"][0]

    same = comparison_notes(_result(140.0, 140.0))
    assert same["cpi"][1] == "same" and same["inflation"][1] == "same"

    no_history = comparison_notes(dict(_result(140.0, 140.0), inflation=None))
    assert no_history["inflation"][1] == "none" and "Dec 2025" in no_history["inflation"][0]
