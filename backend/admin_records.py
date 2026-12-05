"""Admin CPI data management: calculate, validate, save, edit and delete CPI records.

Admin-entered values are written to the same `cpi`, `inflation` and
`purchasing_power` tables the public dashboard reads, so both use one data
source. The `admin_cpi_records` table only records which rows an admin
entered, by whom and when; it holds no values of its own.

Rules that keep the data consistent:
- PSA rows (anything not in admin_cpi_records) are never edited or deleted here.
- A new record must be the month right after the latest CPI month for its area
  and category, so every series stays gap-free (backend.sources.series()
  rejects series with missing months).
- Only the latest month of a series can be deleted, for the same reason.
- Purchasing power and inflation use PSA's formulas in modeling/derive.py.
  Purchasing power is stored for All Items only, as PSA publishes it.
"""

from datetime import datetime

import pandas as pd

from backend import sources
from modeling.derive import to_inflation, to_purchasing_power

ALL_ITEMS = "0 - ALL ITEMS"
BASE_YEAR = 2018
CPI_MIN, CPI_MAX = 1.0, 1000.0
INSUFFICIENT = "Insufficient historical data"

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS admin_cpi_records (
    record_id INT AUTO_INCREMENT PRIMARY KEY,
    date DATE NOT NULL,
    area_id INT NOT NULL,
    category_id INT NOT NULL,
    submitted_by VARCHAR(100) NOT NULL,
    submitted_at DATETIME NOT NULL,
    updated_at DATETIME NULL,
    CONSTRAINT fk_admin_area FOREIGN KEY (area_id) REFERENCES areas(area_id),
    CONSTRAINT fk_admin_category FOREIGN KEY (category_id) REFERENCES categories(category_id),
    CONSTRAINT uq_admin_observation UNIQUE (date, area_id, category_id)
)
"""


# ── Database helpers ────────────────────────────────────────────────────────

def _fetch(sql, params=(), columns=None):
    conn = sources.connect()
    try:
        cursor = conn.cursor()
        cursor.execute(sql, params)
        rows = cursor.fetchall()
        cursor.close()
    finally:
        conn.close()
    return pd.DataFrame(rows, columns=columns) if columns else rows


def ensure_table():
    """Create admin_cpi_records if this database does not have it yet."""
    conn = sources.connect()
    try:
        cursor = conn.cursor()
        cursor.execute(CREATE_TABLE_SQL)
        conn.commit()
        cursor.close()
    finally:
        conn.close()


def refresh_dashboards():
    """Drop cached data so every page reads the database again."""
    sources.clear_cache()
    try:
        import streamlit as st
        st.cache_data.clear()
    except Exception:
        pass


def _month(value):
    return pd.Timestamp(value).to_period("M").to_timestamp()


def _display_name(raw):
    return raw.lstrip(".").strip()


# ── Lookups for the form ────────────────────────────────────────────────────

def areas():
    """Areas in PSA order (national, NCR, ... as in the purchasing power table)."""
    table = _fetch("SELECT area_id, area_name FROM areas", columns=["area_id", "raw"])
    order = _fetch("SELECT area_id, MIN(purchasing_power_id) FROM purchasing_power GROUP BY area_id",
                   columns=["area_id", "order"])
    table = table.merge(order, on="area_id", how="left").sort_values(["order", "raw"])
    table["name"] = table["raw"].map(_display_name)
    return table[["area_id", "name"]].reset_index(drop=True)


def categories():
    table = _fetch("SELECT category_id, category_name FROM categories", columns=["category_id", "name"])
    table["code"] = table["name"].str.split(" - ").str[0].astype(int)
    return table.sort_values("code")[["category_id", "name"]].reset_index(drop=True)


def _category_name(category_id):
    rows = _fetch("SELECT category_name FROM categories WHERE category_id = %s", (int(category_id),))
    return rows[0][0] if rows else None


# ── Series and calculation ─────────────────────────────────────────────────

def cpi_history(area_id, category_id):
    """The full CPI series for one area and category, read fresh from the database."""
    table = _fetch("SELECT date, value FROM cpi WHERE area_id = %s AND category_id = %s ORDER BY date",
                   (int(area_id), int(category_id)), columns=["date", "value"])
    series = pd.Series(pd.to_numeric(table["value"]).astype(float).values,
                       index=pd.to_datetime(table["date"]), name="cpi")
    return series


def next_month(area_id, category_id):
    """The only month a new record may be entered for (the month after the latest)."""
    history = cpi_history(area_id, category_id)
    if history.empty:
        return None
    return history.index.max() + pd.offsets.MonthBegin(1)


def calculate(area_id, category_id, date, cpi_value, history=None):
    """Purchasing power and inflation for a CPI value, using PSA's formulas.

    Returns a dict with purchasing_power, inflation (None if the CPI from the
    same month a year earlier is unavailable), previous_cpi / previous_date,
    and last month's values (last_month_*) for the comparison column.
    """
    date = _month(date)
    history = cpi_history(area_id, category_id) if history is None else history
    with_value = history.copy()
    with_value.loc[date] = float(cpi_value)
    with_value = with_value.sort_index().asfreq("MS")  # monthly, so shift(12) is one year

    inflation = to_inflation(with_value).get(date)
    previous_date = date - pd.DateOffset(years=1)
    previous = with_value.get(previous_date)
    purchasing_power = float(to_purchasing_power(pd.Series([float(cpi_value)])).iloc[0])

    has_previous = previous is not None and pd.notna(previous) and previous != 0

    # Last month's values, for the "compared with last month" column.
    last_date = date - pd.offsets.MonthBegin(1)
    last_cpi = with_value.get(last_date)
    has_last = last_cpi is not None and pd.notna(last_cpi) and last_cpi != 0
    last_inflation = to_inflation(with_value).get(last_date) if has_last else None

    return {
        "cpi": float(cpi_value),
        "purchasing_power": purchasing_power,
        "inflation": float(inflation) if has_previous and pd.notna(inflation) else None,
        "previous_cpi": float(previous) if has_previous else None,
        "previous_date": previous_date,
        "last_month_date": last_date,
        "last_month_cpi": float(last_cpi) if has_last else None,
        "last_month_purchasing_power":
            float(to_purchasing_power(pd.Series([float(last_cpi)])).iloc[0]) if has_last else None,
        "last_month_inflation":
            float(last_inflation) if last_inflation is not None and pd.notna(last_inflation) else None,
    }


def validate_new(area_id, category_id, year, month, cpi_value):
    """Return a list of problems with a new record (empty if it can be saved)."""
    errors = []
    if area_id is None or category_id is None:
        errors.append("Select a region/area and a CPI category.")
        return errors
    try:
        cpi_value = float(cpi_value)
    except (TypeError, ValueError):
        errors.append("Enter a CPI value.")
        return errors
    if not CPI_MIN <= cpi_value <= CPI_MAX:
        errors.append(f"CPI must be between {CPI_MIN:g} and {CPI_MAX:g} (2018 = 100).")

    date = pd.Timestamp(year=int(year), month=int(month), day=1)
    existing = _fetch("SELECT 1 FROM cpi WHERE date = %s AND area_id = %s AND category_id = %s",
                      (date.date(), int(area_id), int(category_id)))
    if existing:
        errors.append(f"A CPI value for {date:%B %Y} already exists for this area and category.")
        return errors
    allowed = next_month(area_id, category_id)
    if allowed is not None and date != allowed:
        errors.append(f"The next month for this area and category is {allowed:%B %Y}. "
                      "Records must follow on from the latest month so the series has no gaps.")
    return errors


# ── Writing ─────────────────────────────────────────────────────────────────

def _write_values(cursor, area_id, category_id, date, cpi_value, result):
    """Upsert CPI, inflation and (All Items only) purchasing power for one month."""
    d = date.date()
    cursor.execute(
        "INSERT INTO cpi (date, area_id, category_id, value, base_year) VALUES (%s, %s, %s, %s, %s) "
        "ON DUPLICATE KEY UPDATE value = VALUES(value)",
        (d, area_id, category_id, cpi_value, BASE_YEAR))
    if result["inflation"] is None:
        cursor.execute("DELETE FROM inflation WHERE date = %s AND area_id = %s AND category_id = %s",
                       (d, area_id, category_id))
    else:
        cursor.execute(
            "INSERT INTO inflation (date, area_id, category_id, value, unit) VALUES (%s, %s, %s, %s, 'percent') "
            "ON DUPLICATE KEY UPDATE value = VALUES(value)",
            (d, area_id, category_id, result["inflation"]))
    if _category_name(category_id) == ALL_ITEMS:
        cursor.execute(
            "INSERT INTO purchasing_power (date, area_id, value, unit, base_year) VALUES (%s, %s, %s, 'peso', %s) "
            "ON DUPLICATE KEY UPDATE value = VALUES(value)",
            (d, area_id, result["purchasing_power"], BASE_YEAR))


def _update_dependent_inflation(cursor, area_id, category_id, date):
    """Recalculate inflation for the same month next year, which uses this month's CPI."""
    later = date + pd.DateOffset(years=1)
    history = cpi_history(area_id, category_id)
    if later in history.index:
        result = calculate(area_id, category_id, later, history[later], history)
        if result["inflation"] is not None:
            cursor.execute(
                "INSERT INTO inflation (date, area_id, category_id, value, unit) VALUES (%s, %s, %s, %s, 'percent') "
                "ON DUPLICATE KEY UPDATE value = VALUES(value)",
                (later.date(), area_id, category_id, result["inflation"]))


def save_new(area_id, category_id, year, month, cpi_value, username):
    """Validate and save a new CPI record. Returns the new record_id."""
    errors = validate_new(area_id, category_id, year, month, cpi_value)
    if errors:
        raise ValueError(" ".join(errors))
    ensure_table()
    area_id, category_id, cpi_value = int(area_id), int(category_id), float(cpi_value)
    date = pd.Timestamp(year=int(year), month=int(month), day=1)
    result = calculate(area_id, category_id, date, cpi_value)

    conn = sources.connect()
    try:
        conn.start_transaction()
        cursor = conn.cursor()
        _write_values(cursor, area_id, category_id, date, cpi_value, result)
        cursor.execute(
            "INSERT INTO admin_cpi_records (date, area_id, category_id, submitted_by, submitted_at) "
            "VALUES (%s, %s, %s, %s, %s)",
            (date.date(), area_id, category_id, username, datetime.now().replace(microsecond=0)))
        record_id = cursor.lastrowid
        conn.commit()
        cursor.close()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    refresh_dashboards()
    return record_id


def get_record(record_id):
    records = list_records()
    match = records[records["record_id"] == int(record_id)]
    if match.empty:
        raise ValueError("That record no longer exists.")
    return match.iloc[0]


def update_record(record_id, cpi_value):
    """Change an admin record's CPI and recalculate everything that depends on it."""
    record = get_record(record_id)
    try:
        cpi_value = float(cpi_value)
    except (TypeError, ValueError):
        raise ValueError("Enter a CPI value.")
    if not CPI_MIN <= cpi_value <= CPI_MAX:
        raise ValueError(f"CPI must be between {CPI_MIN:g} and {CPI_MAX:g} (2018 = 100).")

    area_id, category_id, date = int(record["area_id"]), int(record["category_id"]), record["date"]
    result = calculate(area_id, category_id, date, cpi_value)
    conn = sources.connect()
    try:
        conn.start_transaction()
        cursor = conn.cursor()
        _write_values(cursor, area_id, category_id, date, cpi_value, result)
        cursor.execute("UPDATE admin_cpi_records SET updated_at = %s WHERE record_id = %s",
                       (datetime.now().replace(microsecond=0), int(record_id)))
        conn.commit()
        _update_dependent_inflation(cursor, area_id, category_id, date)
        conn.commit()
        cursor.close()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    refresh_dashboards()
    return result


def can_delete(record):
    """Only the latest month of a series can be deleted (otherwise it would leave a gap)."""
    latest = cpi_history(record["area_id"], record["category_id"]).index.max()
    return pd.Timestamp(record["date"]) == latest


def delete_record(record_id):
    """Delete an admin record and its CPI, inflation and purchasing power values."""
    record = get_record(record_id)
    if not can_delete(record):
        raise ValueError("Only the latest month of an area and category can be deleted, "
                         "so the series is left without gaps. Delete the later months first.")
    area_id, category_id, d = int(record["area_id"]), int(record["category_id"]), record["date"].date()
    conn = sources.connect()
    try:
        conn.start_transaction()
        cursor = conn.cursor()
        cursor.execute("DELETE FROM inflation WHERE date = %s AND area_id = %s AND category_id = %s",
                       (d, area_id, category_id))
        if record["category"] == ALL_ITEMS:
            cursor.execute("DELETE FROM purchasing_power WHERE date = %s AND area_id = %s", (d, area_id))
        cursor.execute("DELETE FROM cpi WHERE date = %s AND area_id = %s AND category_id = %s",
                       (d, area_id, category_id))
        cursor.execute("DELETE FROM admin_cpi_records WHERE record_id = %s", (int(record_id),))
        conn.commit()
        cursor.close()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    refresh_dashboards()


# ── Reading ─────────────────────────────────────────────────────────────────

RECORD_COLUMNS = ["record_id", "date", "area_id", "category_id", "area", "category", "cpi",
                  "inflation", "submitted_by", "submitted_at", "updated_at"]


def list_records():
    """All admin-submitted records, newest submission first."""
    ensure_table()
    table = _fetch("""
        SELECT r.record_id, r.date, r.area_id, r.category_id, a.area_name, c.category_name,
               p.value, i.value, r.submitted_by, r.submitted_at, r.updated_at
        FROM admin_cpi_records r
        JOIN areas a ON a.area_id = r.area_id
        JOIN categories c ON c.category_id = r.category_id
        LEFT JOIN cpi p ON p.date = r.date AND p.area_id = r.area_id AND p.category_id = r.category_id
        LEFT JOIN inflation i ON i.date = r.date AND i.area_id = r.area_id AND i.category_id = r.category_id
        ORDER BY r.submitted_at DESC, r.record_id DESC
    """, columns=RECORD_COLUMNS)
    table["date"] = pd.to_datetime(table["date"])
    table["area"] = table["area"].map(_display_name)
    table["cpi"] = pd.to_numeric(table["cpi"]).astype(float)
    table["inflation"] = pd.to_numeric(table["inflation"]).astype(float)
    table["purchasing_power"] = to_purchasing_power(table["cpi"]) if len(table) else pd.Series(dtype=float)
    table["submitted_at"] = pd.to_datetime(table["submitted_at"])
    table["updated_at"] = pd.to_datetime(table["updated_at"])
    return table


def summary():
    """Values for the admin summary cards."""
    records = list_records()
    if records.empty:
        return {"count": 0, "latest": None}
    return {"count": len(records), "latest": records.iloc[0]}
