# Plan: Dashboard category chips

## Goal
Replace the `st.multiselect` category picker in the dashboard's Price Trend card with per-category chips so each category is its own selectable chip/button.

## Affected file
`C:\PresyoPH\app\pages\dashboard.py` — `price_trend_card()` (lines 42–55)

## Current behavior
- `st.multiselect("Categories", labels, default=[...], key="home_groups")` returns a list of selected category labels.
- The list drives `frame = pd.DataFrame({g: data.get_series(...) for g in chosen})` and the chart.

## Design decision
Use `st.segmented_control` with `selection_mode="multi"` (Streamlit 1.64.0 supports multi selection). It renders as segmented pills/chips, keeps a single widget, and returns the selected labels — matching the existing `chosen` list shape so downstream data calls are unchanged.

- Label: keep `label_visibility="collapsed"` and key `home_groups` unchanged to avoid breaking session state.
- Default: same as before — `TREND_GROUPS` that exist in `labels`.
- If `segmented_control` multi-mode is unavailable/unsupported, fallback: one `st.toggle` per category backed by `st.session_state["home_groups"]`.

## What changes
1. In `price_trend_card`, replace `st.multiselect(...)` with `st.segmented_control(..., selection_mode="multi")`.
2. Keep `key="home_groups"` and the same default list.
3. Keep `chosen` variable and all downstream logic identical (no data/backend changes).
4. Wrap chips in a compact row so they don't overflow; use horizontal scroll or wrapping via CSS if needed.

## Risk
- Low: only the selection widget changes; data calls, keys, and chart logic stay the same.
- Medium: if many categories (13), chips may crowd the card; mitigated by the card's existing scroll/overflow behavior.

## Validation
- App imports cleanly (`import app.pages.dashboard`).
- App runs on `http://localhost:8501` without errors.
- Dashboard Price Trend card shows chips; selecting/deselecting updates the chart.
- Default categories selected on first load match previous multiselect default.

## No-removal checklist
- Period selectbox stays.
- All category labels remain selectable (now via chips).
- Chart, KPIs, and all other dashboard elements unchanged.
- `home_groups` session_state key preserved.

Approve to implement? One page only — `app/pages/dashboard.py`.
