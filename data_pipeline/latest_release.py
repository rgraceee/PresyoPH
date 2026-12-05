"""Apply PSA's latest OpenSTAT release on top of the cleaned historical data.

The historical Excel files end in August 2026. PSA's November 2026 release
(datasets/raw/*_Nov2026.csv.gz) covers the whole series up to November 2026,
including PSA's revisions to earlier months. This module reads that release
and merges it in: release values replace older values for the same month,
area and category, and months that are new in the release are added.
"""

import pandas as pd


def read_release(path, key_columns):
    """Read one OpenSTAT CSV export into long format.

    The file has a title line, then a header row: Geolocation, a description
    column, then one column per month ("2026 Nov") plus yearly "Ave" columns.
    Months PSA has not released yet are marked "..".
    """
    raw = pd.read_csv(path, skiprows=1, dtype=str)
    raw = raw.rename(columns={raw.columns[0]: "area", raw.columns[1]: "category"})

    month_columns = [c for c in raw.columns[2:] if not c.endswith("Ave")]

    long_df = raw.melt(
        id_vars=["area", "category"],
        value_vars=month_columns,
        var_name="period",
        value_name="value",
    )
    long_df["date"] = pd.to_datetime(long_df["period"], format="%Y %b")
    long_df["value"] = pd.to_numeric(long_df["value"].str.strip(), errors="coerce")

    print(f"\n--- {path.name} (latest PSA release) ---")
    print("Rows in file:", len(raw))
    print("Date range in file:", long_df["date"].min(), "to", long_df["date"].max())

    return long_df[["date"] + key_columns + ["value"]]


def apply_release(clean, release, keys):
    """Return clean with the release's values merged in.

    Only areas and categories already in clean are kept, so the release's
    detailed sub-commodity rows are ignored. For each key in both, the
    release value is used; keys only in the release are appended.
    """
    clean = clean.copy()
    clean["date"] = pd.to_datetime(clean["date"])

    in_scope = pd.Series(True, index=release.index)
    for col in keys:
        if col != "date":
            in_scope &= release[col].isin(clean[col].unique())
    release = release[in_scope]

    unreleased = release["value"].isna()
    print("Observations in project scope:", len(release))
    print("Unreleased observations removed (\"..\"):", unreleased.sum())
    if unreleased.any():
        print("Unreleased months:",
              ", ".join(sorted(release.loc[unreleased, "date"].dt.strftime("%Y-%m").unique())))
    release = release[~unreleased]

    merged = clean.merge(release, on=["date"] + keys, how="outer",
                         suffixes=("_old", ""), indicator=True)

    both = merged["_merge"] == "both"
    revised = both & ((merged["value"] - merged["value_old"]).abs() > 1e-9)
    added = merged["_merge"] == "right_only"

    print("Values revised by PSA:", revised.sum())
    if revised.any():
        print(merged.loc[revised].groupby("date").size()
              .rename("revised values").to_string())
    print("New observations added:", added.sum())
    if added.any():
        print("New months:",
              ", ".join(sorted(merged.loc[added, "date"].dt.strftime("%Y-%m").unique())))

    merged["value"] = merged["value"].fillna(merged["value_old"])

    extra_columns = [c for c in clean.columns if c not in ["date", "value"] + keys]
    for col in extra_columns:
        merged[col] = merged[col].fillna(clean[col].iloc[0])

    result = merged[clean.columns]
    for col in extra_columns:
        result[col] = result[col].astype(clean[col].dtype)

    # Keep the original row order within each month (e.g. PSA's area order).
    key_order = clean[keys].drop_duplicates().reset_index(drop=True)
    key_order["_order"] = range(len(key_order))
    result = result.merge(key_order, on=keys, how="left")
    result = result.sort_values(["date", "_order"]).drop(columns="_order")
    return result.reset_index(drop=True)
