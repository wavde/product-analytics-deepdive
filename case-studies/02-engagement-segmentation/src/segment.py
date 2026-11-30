"""
K-means engagement segmentation, complementary to RFM.

Pulls four engagement features per active user from DuckDB:
    views_28d, distinct_active_days_28d, purchase_count, total_revenue_cents

Standardizes, fits k-means with k=4, prints cluster centroids and sizes.

Why k=4?
    A starting point, not a validated choice. On the default case 01 data it
    yields one power-user cluster, two buyer clusters that differ mainly in
    activity (``label_clusters`` names them engaged_buyers_high and
    engaged_buyers_low) and one casual cluster; no cluster gets the
    active_browsers name. For a shipped
    segmentation we'd validate k via silhouette/elbow + business
    interpretability, not blind selection.
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler

HERE = Path(__file__).resolve().parent
DB_PATH = HERE.parent.parent / "01-funnel-and-retention" / "data" / "ecommerce.db"


FEATURE_QUERY = """
WITH window_bounds AS (
    SELECT
        MAX(event_time)                       AS panel_end,
        MAX(event_time) - INTERVAL 28 DAY     AS window_start
    FROM events
),
features AS (
    SELECT
        e.user_id,
        COUNT(*) FILTER (WHERE e.event_name = 'view_product')              AS views_28d,
        COUNT(DISTINCT DATE_TRUNC('day', e.event_time))                    AS active_days_28d,
        COUNT(*) FILTER (WHERE e.event_name = 'purchase')                  AS purchase_count,
        COALESCE(SUM(e.revenue_cents) FILTER (WHERE e.event_name = 'purchase'), 0) AS revenue_cents
    FROM events e
    CROSS JOIN window_bounds w
    WHERE e.event_time >= w.window_start
    GROUP BY e.user_id
)
SELECT * FROM features WHERE views_28d > 0 ORDER BY user_id
"""


def load_features(db_path: Path = DB_PATH) -> pd.DataFrame:
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        return con.execute(FEATURE_QUERY).fetch_df()
    finally:
        con.close()


def fit_kmeans(
    features: pd.DataFrame,
    k: int = 4,
    seed: int = 0,
) -> tuple[pd.DataFrame, KMeans, StandardScaler]:
    """Fit standardized k-means; return features-with-cluster, model, scaler."""
    cols = ["views_28d", "active_days_28d", "purchase_count", "revenue_cents"]
    X = features[cols].to_numpy(dtype=float)
    scaler = StandardScaler().fit(X)
    Xs = scaler.transform(X)
    model = KMeans(n_clusters=k, n_init=10, random_state=seed).fit(Xs)
    out = features.copy()
    out["cluster"] = model.labels_
    return out, model, scaler


def cluster_summary(labelled: pd.DataFrame) -> pd.DataFrame:
    """Per-cluster mean of each feature and user count: the table you'd put in a deck."""
    cols = ["views_28d", "active_days_28d", "purchase_count", "revenue_cents"]
    summary = (
        labelled.groupby("cluster")[cols].mean().round(2)
        .assign(n_users=labelled.groupby("cluster").size())
        .sort_values("revenue_cents", ascending=False)
        .reset_index()
    )
    summary["revenue_dollars"] = (summary["revenue_cents"] / 100).round(2)
    return summary[["cluster", "n_users", "views_28d", "active_days_28d",
                    "purchase_count", "revenue_dollars"]]


def _tier_suffixes(n: int) -> list[str]:
    if n == 2:
        return ["high", "low"]
    if n == 3:
        return ["high", "mid", "low"]
    return [f"tier{i}" for i in range(1, n + 1)]


def label_clusters(summary: pd.DataFrame) -> pd.DataFrame:
    """Heuristic naming so the table reads like a memo, not numbers.

    Every cluster gets a distinct name. Exactly one cluster (highest revenue,
    ties broken by lowest cluster id) is ``power_users``. The rest get a base
    name from simple rules. When several clusters share a base name, each one
    gets a suffix ranked by revenue, e.g. ``engaged_buyers_high`` and
    ``engaged_buyers_low``.
    """
    out = (
        summary.sort_values(["revenue_dollars", "cluster"], ascending=[False, True])
        .reset_index(drop=True)
    )
    base = []
    for i, row in out.iterrows():
        if i == 0:
            base.append("power_users")
        elif row["purchase_count"] >= 1:
            base.append("engaged_buyers")
        elif row["active_days_28d"] >= 5:
            base.append("active_browsers")
        else:
            base.append("casual_visitors")

    names = list(base)
    for name in dict.fromkeys(base):
        positions = [i for i, b in enumerate(base) if b == name]
        if len(positions) > 1:
            for pos, suffix in zip(positions, _tier_suffixes(len(positions)), strict=True):
                names[pos] = f"{name}_{suffix}"

    out.insert(1, "segment", names)
    return out
