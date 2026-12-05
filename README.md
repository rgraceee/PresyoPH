# PresyoPH

Dashboard for Philippine CPI, inflation, purchasing power, and FIES data,
with CPI forecasts. Built with Streamlit; data is served from a MySQL
database (XAMPP).

## Setup

Requires Python 3.13 and [XAMPP](https://www.apachefriends.org/) (MySQL/MariaDB).

### 1. Python environment

Windows:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

macOS / Linux:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

### 2. Database

1. Open the XAMPP Control Panel and start **MySQL**.
2. Import `database/presyoph_db.sql`. It creates the `presyoph_db` database
   and loads the data. In phpMyAdmin (http://localhost/phpmyadmin), open the
   **Import** tab without selecting a database. From a terminal:

   ```powershell
   cmd /c "C:\xampp\mysql\bin\mysql -u root < database\presyoph_db.sql"
   ```

   To re-import, drop the old database first (`DROP DATABASE presyoph_db;`),
   since the dump does not overwrite existing tables.

   The data runs to **November 2026**. If you already have an older copy of
   `presyoph_db` (data to August 2026), either drop it and re-import the dump,
   or update it in place with `python data_pipeline/load_database.py`, which
   adds the new months and applies PSA's revisions.
3. Check the import. These row counts should match:

   | Table              | Rows    |
   |--------------------|---------|
   | `cpi`              | 179,760 |
   | `inflation`        | 159,600 |
   | `purchasing_power` | 12,840  |
   | `fies`             | 4,554   |
   | `areas`            | 120     |
   | `categories`       | 14      |

The backend uses XAMPP's default login (`root`, no password, `localhost:3306`).
If yours is different, set these environment variables before running the app:
`DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`.

## Running

MySQL must be running before you start the app or the tests.

```powershell
.venv\Scripts\python -m streamlit run app/streamlit_app.py
```

The dashboard opens at http://localhost:8501. Data is cached at startup, so
restart Streamlit after you re-import the database.

Run the tests:

```powershell
.venv\Scripts\python -m pytest
```

## Admin Dashboard

The public dashboard needs no login. Administrators sign in with **Login** at
the bottom of the sidebar to add CPI records; purchasing power and inflation are
calculated automatically and appear on the public dashboard as soon as a record
is saved. Submitted records are listed on the **CPI Records** page (sidebar,
under Admin), where they can be searched, viewed, edited and deleted.

Create an admin account once, on the computer that runs the app:

```powershell
.venv\Scripts\python -m app.ui.auth add admin
```

It asks for a password (at least 8 characters) and saves only a hash of it in
`.streamlit/secrets.toml`, which git ignores, so it is never uploaded. Run it
again with the same name to change the password, or with another name to add a
second admin. Restart Streamlit afterwards.

How admin records work:

- Values go into the same `cpi`, `inflation` and `purchasing_power` tables the
  dashboard reads. The `admin_cpi_records` table (created automatically) only
  records who entered each row and when.
- A record must be the month after the latest one for its area and category
  (no gaps). PSA data cannot be edited or deleted from the admin panel, and only
  the latest month of a series can be deleted.
- Purchasing power is saved for All Items only, as PSA publishes it.
- Rankings across regions or categories use the latest month that is complete
  for all of them, so a partly entered month never shows a half-empty ranking.
- Admin records make the row counts in `data_pipeline/validate_database.py`
  differ from the PSA totals; that is expected. A later PSA release loaded with
  `load_database.py` replaces admin values for the same months.
- The forecast is not refit automatically; run `python -m modeling.run_pipeline`
  to include new national All Items months in it.

## Project layout

| Path             | Contents                                              |
|------------------|-------------------------------------------------------|
| `app/`           | Streamlit dashboard (pages, chart components, theme) |
| `backend/`       | Data access layer used by the dashboard               |
| `modeling/`      | CPI forecasting models                                |
| `data_pipeline/` | ETL scripts: preprocessing, loading, validation      |
| `database/`      | MySQL schema and data dump                            |
| `datasets/`      | Cleaned datasets and model outputs                    |
| `tests/`         | pytest suite                                          |
