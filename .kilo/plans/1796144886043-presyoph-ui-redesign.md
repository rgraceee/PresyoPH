# PresyoPH UI/Front-End Redesign Plan

## Phase 1 — Explore (findings, read-only)

**Stack / entry**
- Streamlit 1.64.0, Plotly 7.1.0, pandas 3.0.6. Entry: `app/streamlit_app.py:14` (`st.set_page_config`, `st.navigation`). Run: `.venv\Scripts\python -m streamlit run app/streamlit_app.py`.
- Theme config: `.streamlit/config.toml` (light base, primary `#1B5E4B`, cream bg `#F7F6EF`, Nunito Sans).
- CSS: `app/ui/static/presyoph.css` (538 lines; deep-green sidebar gradient, radius 10px, Nunito Sans + Caveat).
- Tokens: `app/ui/theme.py` (colors, number formats), `app/ui/tokens.py` (Figma colors, wording). Shell: `app/ui/shell.py` (sidebar, topbar, page_header, kpi_card, insight_card, chips, SVG icons). Charts: `app/ui/charts.py` + `app/components/forecast_charts.py` (Plotly). Pages: `app/pages/{dashboard,trends,categories,finances,regional,forecasts,reports,data_explorer,about}.py`. Backend (`backend/data.py`) is NOT touched.

**9 pages / element inventory**

| Page | File | UI elements (must all be preserved) |
|---|---|---|
| Dashboard | `app/pages/dashboard.py` | greeting header, 4 KPI cards (CPI, Inflation, Peso Purchasing Power, Avg Household Spending), Price Trend chart (period + category multiselect), Forecast chart + projected purchasing-power mini card, Regional ranking bar chart + legend, Top 5 price increases ranked list, Savings-by-decile banded column chart, Key Insights (3 items + "View detailed report" link) |
| Price Trends | `app/pages/trends.py` | header chip, filter bar (Region, Start Date, End Date), CPI+Inflation dual-axis chart, Period Summary (3 mini cards), Trend Insight card, inflation-stats caption |
| Household Necessities | `app/pages/categories.py` | header chip, filter bar (Category, Period, Current Category Index stat), Category Price Trend chart, "Show all 13 categories" toggle, Category Comparison HTML table w/ pp-bar, Fastest-Rising Categories ranked list |
| Purchasing Power | `app/pages/finances.py` | header pill, filter bar (Income Level, Area, Monthly/Annual segmented, Selected segment stat), Purchasing Power Trend chart, Household Snapshot (3 mini cards), Financial Insight card, Income/Spending/Savings grouped bar chart, FIES note info |
| Household Analysis | `app/pages/regional.py` | header chip, filter bar (Indicator, Region Group, Selected Region, Month, Category), Selected Region stat, ties caption, Regional Ranking HTML table w/ pp-bar + legend, Regional Comparison Table HTML table, "Notes on regions and indicators" expander |
| Forecasting | `app/pages/forecasts.py` | header chip, filter bar (indicator segmented, horizon segmented, Show other models toggle, Projected Change stat), Historical vs Forecast chart, base-effect info + CPI-only caption, Forecast Results HTML table, Download forecast CSV button |
| Reports | `app/pages/reports.py` | header pill, filter bar (Report Type, Date Period, Region, Generate button), Recent Reports list (View + Download buttons each), Report Details (findings + Download data CSV), report table via st.dataframe |
| Data Explorer | `app/pages/data_explorer.py` | header pill, Dataset selectbox, Date range slider + Areas/Categories multiselects (or FIES areas/income multiselects + FIES note), row count, st.dataframe, Download CSV button |
| About / Methodology | `app/pages/about.py` | header, Data sources table w/ links, Definitions list, Methodology list (model info), Limitations list |

**Flow** `streamlit_app.py` → `shell.inject_css()` → `shell.sidebar(PAGES)` + `shell.topbar(PAGES)` → `st.navigation(...).run()` → page `render()` → `shell.footer()`. UI code is mixed with data fetching inside each page `render()` (calls `backend.data.*` directly). Widget/session_state keys that MUST NOT change: `home_period`, `home_groups`, `cat_select`, `cat_period`, `cat_all`, `trend_area`, `trend_start`, `trend_end`, `reg_indicator`, `reg_group`, `reg_region`, `reg_month`, `reg_category`, `pp_group`, `pp_area_sel`, `pp_view`, `rep_kind`, `rep_month`, `rep_area`, `rep_selected`, `reports`, `fc_download`, `view_{id}`, `dl_{id}`, `csv_{id}`, `sr_{i}`, `global_search`, `_goto`.

**Shared/duplicated UI** — `shell.py` (sidebar, topbar, KPI, chips, insight, ranked list, legend), `charts.py` (LAYOUT + 6 figure builders), `forecast_charts.py` (duplicate forecast/model-comparison figures), `theme.py` + `tokens.py` (overlapping color constants), inline HTML tables in `categories.py`, `regional.py`, `forecasts.py` (`.pp-tbl`, `.pp-bar`), per-page min-height hacks in CSS.

## Phase 2 — Plan

### A. Architecture summary (max 15 lines)
- One design-system module (`app/ui/design.py`) holding tokens + a single global CSS string injected once via `shell.inject_css()`.
- Shared helpers in `app/ui/components.py`: `page_header`, `section_card`, `kpi_card`, `chip`, `pill`, `insight_card`, `themed_figure` (single Plotly theme), `data_table` (rounded/sticky-header table), `filter_bar`.
- `shell.py` keeps sidebar/topbar/footer but restyled; sidebar becomes a floating white card with "Main"/"Manage" groups and stroke icons.
- Each page keeps its existing `render()` and all widget/session_state keys; only markup/CSS/chart styling changes inside containers.
- Chart library stays Plotly; every figure funnels through `themed_figure` so palette/grid/tooltip/forecast styling is consistent.

### B. Design-system files to create / touch
| File | Action | Touches |
|---|---|---|
| `app/ui/design.py` | CREATE: color tokens (#1F6B4A accent, #E6F2EA tint, #14261D ink, #6B7A72 muted, amber/orange/red data colors), Plus Jakarta Sans font import, global CSS string | `app/ui/shell.py` (`inject_css` reads it), all pages (helpers) |
| `app/ui/components.py` | CREATE: `page_header`, `section_card`, `kpi_card`, `chip`, `pill`, `insight_card`, `themed_figure`, `data_table`, `filter_bar` | all page files |
| `app/ui/shell.py` | EDIT: sidebar (floating card, pill active state), topbar, `inject_css` source, remove emoji (none present—uses SVG already) | `streamlit_app.py` (unchanged) |
| `app/ui/charts.py` | EDIT: route all figures through `themed_figure`; keep every trace/axis/legend/tooltip | pages using charts |
| `app/ui/theme.py` | EDIT: align color names to spec (keep `format_value`/`format_error`) | pages |
| `app/ui/static/presyoph.css` | REWRITE: white bg, white cards #E8EEE9 border radius 24px, 1.8px stroke icons, responsive KPI grid | all pages |
| `.streamlit/config.toml` | EDIT: background #FFFFFF, font Plus Jakarta Sans | app |
| All 9 `app/pages/*.py` | EDIT: swap inline HTML/CSS for helpers, wrap content in `section_card`, restyle charts/tables | — |

### C. Per-page redesign plan (implementation order)
1. **Shared system first**: `design.py` tokens+CSS, `components.py` helpers, `shell.py` sidebar/topbar/footer restyle, `config.toml`, `theme.py` alignment. Risk: medium (touches everything).
2. **About / Methodology** (`app/pages/about.py`): hero header card → source/definitions/methodology/limitations each in `section_card`, table restyled. Risk: low.
3. **Data Explorer** (`app/pages/data_explorer.py`): hero header + filter bar, dataset section card with filters above inputs, st.dataframe inside rounded scroll container, download button. Risk: low.
4. **Reports** (`app/pages/reports.py`): hero header + filter bar, Recent Reports card (list w/ View + Download), Report Details card, report table card. Risk: low.
5. **Purchasing Power** (`app/pages/finances.py`): hero header + filter bar, trend chart card, Household Snapshot KPI group + insight card, grouped bar chart card + FIES note. Risk: medium (segmented control + mini cards).
6. **Household Necessities** (`app/pages/categories.py`): hero header + filter bar, trend chart card, toggle, Category Comparison table card, Fastest-Rising ranked list card. Risk: medium (HTML table → `data_table`).
7. **Price Trends** (`app/pages/trends.py`): hero header + filter bar, dual-axis chart card, Period Summary KPI group + Trend Insight card side-by-side. Risk: medium (dual axis).
8. **Regional** (`app/pages/regional.py`): hero header + filter bar, Selected Region stat, Ranking table card + Comparison table card side-by-side, notes expander. Risk: medium (two HTML tables).
9. **Forecasting** (`app/pages/forecasts.py`): hero header + filter bar, forecast chart card (prediction band + dashed forecast line), Results table card + download button. Risk: medium.
10. **Dashboard** (`app/pages/dashboard.py`) LAST (most complex): hero header + 4 KPI cards, then grid of section cards: Price Trend, Forecast, Regional ranking, Top increases, Savings, Insights. Risk: high (most elements, min-height hacks).

### D. No-removal checklist
Every existing chart, table, KPI, filter, tab, legend, tooltip, export/download button, insight box, and interaction maps 1:1 into the new layout on the same page; only CSS class/markup changes. No `st.` widget key, `session_state` key, callback, or data call is removed or renamed. All `config={"displayModeBar": False}`, download buttons, page links, toggles, segmented controls, multiselects, and expanders stay.

### E. Needs backend change
None anticipated — presentation only. If a page needs data reshaped purely for display, that is done in the page (no backend change).

### Testing checklist
- App starts: `.venv\Scripts\python -m streamlit run app/streamlit_app.py` → localhost:8501.
- MySQL running; database imported (row counts per README).
- All 9 pages load without errors; every chart/table/KPI/filter/export still present.
- Widget keys unchanged → navigation, search, report generation, and downloads still work.
- `npm run lint`/`pytest` if configured (pytest.ini present).
- Responsive check: narrow browser → KPI columns stack, sidebar stacks.

Approve to start Phase 3, one page at a time.
