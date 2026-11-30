"""Generate the hero chart shown in README.md.

Every number is computed at run time from the repo's own deterministic outputs.
Sources: (1) funnel and (2) weekly retention from case 01's generator (seed 7) and its SQL;
(3) revenue by decile from case 02's SQL on the same data; (4) correct answers from case 04's
committed results/evidence.json.

Run:  python scripts/make_hero.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CASE_01 = ROOT / "case-studies" / "01-funnel-and-retention"
CASE_02 = ROOT / "case-studies" / "02-engagement-segmentation"
CASE_04 = ROOT / "case-studies" / "04-ai-analyst-reliability"
OUT = ROOT / "docs" / "hero.png"

sys.path.insert(0, str(CASE_01 / "src"))
from generate_data import END_DATE, simulate  # noqa: E402


def case_01_connection() -> duckdb.DuckDBPyConnection:
    """In-memory DuckDB holding case 01's default data (20,000 users, seed 7)."""
    users, events = simulate()
    con = duckdb.connect()
    con.register("users_df", users)
    con.register("events_df", events)
    con.execute("CREATE TABLE users AS SELECT * FROM users_df")
    con.execute("CREATE TABLE events AS SELECT * FROM events_df")
    return con


def query(con: duckdb.DuckDBPyConnection, path: Path) -> pd.DataFrame:
    return con.execute(path.read_text()).fetch_df()


def panel_funnel(ax: plt.Axes, con: duckdb.DuckDBPyConnection) -> None:
    row = query(con, CASE_01 / "sql" / "01_funnel_overall.sql").iloc[0]
    steps = ["Viewed", "Carted", "Checkout", "Purchased"]
    counts = [int(row[c]) for c in ("viewed", "carted", "checkout", "purchased")]
    bars = ax.barh(steps[::-1], counts[::-1], color="#4c72b0")
    for bar, c in zip(bars, counts[::-1], strict=True):
        ax.text(c + counts[0] * 0.01, bar.get_y() + bar.get_height() / 2,
                f"{c:,} ({c / counts[0]:.1%})", va="center", fontsize=9)
    drops = [1 - b / a for a, b in zip(counts, counts[1:], strict=False)]
    worst = max(range(len(drops)), key=drops.__getitem__)
    ax.set_xlim(0, counts[0] * 1.35)
    ax.set_xlabel("Users (first view, stages within 24 h)")
    ax.set_title(f"Case 01 funnel: {counts[-1] / counts[0]:.1%} view to purchase\n"
                 f"Biggest drop: {steps[worst]} to {steps[worst + 1]} ({drops[worst]:.1%})")
    ax.grid(True, axis="x", alpha=0.3)


def panel_retention(ax: plt.Axes, con: duckdb.DuckDBPyConnection) -> None:
    df = query(con, CASE_01 / "sql" / "02_retention_weekly.sql")
    week_end = pd.to_datetime(df["cohort_week"]) + pd.to_timedelta(
        (df["week_offset"] + 1) * 7, unit="D")
    full = df[week_end <= pd.Timestamp(END_DATE)]
    pooled = full.groupby("week_offset")[["active_users", "cohort_size"]].sum()
    pct = 100 * pooled["active_users"] / pooled["cohort_size"]
    ax.plot(pct.index, pct.to_numpy(), lw=2, marker="o", markersize=4, color="#4c72b0")
    later = pct.loc[1:]
    ax.set_xlabel("Weeks since signup (W+0 = signup week)")
    ax.set_ylabel("% of cohort active (full weeks, pooled)")
    ax.set_title(f"Case 01 weekly retention: W+0 {pct.loc[0]:.0f}%\n"
                 f"W+1 to W+{later.index.max()}: flat at {later.min():.0f}-{later.max():.0f}%")
    ax.set_ylim(0, 100)
    ax.grid(True, alpha=0.3)


def panel_revenue(ax: plt.Axes, con: duckdb.DuckDBPyConnection) -> None:
    df = query(con, CASE_02 / "sql" / "03_revenue_concentration.sql")
    ax.bar(df["revenue_decile"], df["pct_of_total_revenue"], color="#55a868")
    ax.set_xticks(df["revenue_decile"])
    ax.set_xlabel("Purchaser revenue decile (1 = top)")
    ax.set_ylabel("% of total revenue")
    top = df["pct_of_total_revenue"].iloc[0]
    top3 = df["cumulative_pct"].iloc[2]
    ax.set_title(f"Case 02 revenue concentration\nTop decile {top:.0f}%, top three {top3:.0f}%")
    ax.grid(True, axis="y", alpha=0.3)


def panel_ai_analyst(ax: plt.Axes) -> None:
    ev = json.loads((CASE_04 / "results" / "evidence.json").read_text(encoding="utf-8"))
    conditions = ["no_context", "schema_only", "full_context"]
    models = [("claude-opus-5.5", "#4c72b0"), ("claude-haiku-5.5", "#dd8452")]
    n = int(ev["run.claude-opus-5.5.t0.full_context.n"]["value"])
    width = 0.38
    for i, (model, color) in enumerate(models):
        vals = [int(ev[f"run.{model}.t0.{c}.correct"]["value"]) for c in conditions]
        xs = [x + (i - 0.5) * width for x in range(len(conditions))]
        bars = ax.bar(xs, vals, width, color=color, label=model)
        ax.bar_label(bars, fontsize=8)
    ax.set_xticks(range(len(conditions)), conditions)
    ax.set_ylim(0, n * 1.15)
    ax.set_ylabel(f"Correct answers (of {n})")
    ax.set_title("Case 04 AI analyst, first trial\nCorrect answers by context given")
    ax.legend(loc="upper left", fontsize=8)
    ax.grid(True, axis="y", alpha=0.3)


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    con = case_01_connection()
    try:
        fig, axes = plt.subplots(1, 4, figsize=(20, 4.4))
        panel_funnel(axes[0], con)
        panel_retention(axes[1], con)
        panel_revenue(axes[2], con)
        panel_ai_analyst(axes[3])
    finally:
        con.close()
    fig.suptitle("product-analytics-deepdive: simulated e-commerce data (cases 01, 02) "
                 "and AI-analyst runs (case 04)", fontsize=13, y=1.03)
    fig.tight_layout()
    fig.savefig(OUT, dpi=120, bbox_inches="tight", metadata={"Software": None})
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
