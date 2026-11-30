# Case Study 01: Funnel Conversion + Cohort Retention

**Dataset:** Simulated 3-month e-commerce event log (20,000 users, 647,190 events), generated locally.
**Tools:** DuckDB (local SQL engine with window functions), Python (pandas).

## TL;DR

With `seed=7` (default):
- Overall view → purchase conversion is **10.1%** (1,905 of 18,894 viewers). The biggest loss is between "view" and "add to cart": 43.4% of viewers add to cart, so 56.6% drop off.
- **Device makes no difference.** View-to-cart is 44.1% on mobile, 42.5% on desktop and 41.9% on tablet, and view-to-purchase is 9.6-10.3% on all three. The generator gives every device the same funnel, so these gaps are noise.
- **Weekly retention is flat, not decaying.** For cohorts with a full week of data, 79-83% of users are active in every week from W+1 to W+11. The generator gives each user a constant session rate and no churn, so there is no decay curve to find. Revenue is skewed, though: the top 30% of purchasers bring in about 65% of it ([case 02](../02-engagement-segmentation/)).

## Business framing

If you were a DS partnered with a PM running this storefront, the two natural questions are:

1. **"Where in the funnel should we focus product investment?"** The funnel + device split answers this.
2. **"Is our product growing or just refilling a leaky bucket?"** Cohort retention curves answer this.

This case study is the 2-hour version of what you'd expect to turn in on day 1 of a new role.

## How to reproduce

```bash
cd case-studies/01-funnel-and-retention
python src/generate_data.py        # writes data/ecommerce.db
python src/run_analysis.py         # executes all 3 SQL queries and prints results
```

Everything is deterministic (seed=7). CI runs both steps end-to-end.

## Queries

| File | Question |
|------|----------|
| [`sql/01_funnel_overall.sql`](sql/01_funnel_overall.sql) | Overall 4-step conversion rates |
| [`sql/02_retention_weekly.sql`](sql/02_retention_weekly.sql) | Weekly cohort retention for 12 weeks |
| [`sql/03_funnel_by_device.sql`](sql/03_funnel_by_device.sql) | Funnel broken out by device type |

The funnel queries (01, 03) use:
- Conditional aggregation (`COUNT(*) FILTER (WHERE ...)`)
- The "ordering constraint" pattern (step N's timestamp must exceed step N-1's), which is the most common interview pitfall in funnel SQL.

## Methodology notes

- **First-session funnel.** We anchor to each user's first `view_product` and ask whether subsequent stages happened within 24 hours. This avoids inflating conversion rate via repeat sessions.
- **Window for retention.** Weeks are defined via `DATE_TRUNC('week', ...)` so W+0 is the signup week itself. It reads 52-59%, not 100%: signing up is not an event, so W+0 only counts users who also had a session later in their signup week.
- **Right-censoring.** For cohorts near the end of the data window, weeks after 31 March are mechanically zero, and the week of 31 March holds only that one day of data (17-21%). A real memo would either drop those cohort-weeks or use a hazard-model framing.
- **Dialect notes.** The checked-in queries are DuckDB SQL. Spark translations need small rewrites:
  - DuckDB: `INTERVAL 24 HOUR` ; Spark: `INTERVAL '24' HOUR`
  - DuckDB supports `FILTER (WHERE ...)` ; Spark needs `SUM(CASE WHEN ... THEN 1 END)`.

## What I'd do next

1. **Metric decomposition.** Express conversion rate as a product of stage conversion rates and track each as a leading indicator.
2. **North-star candidate.** Propose "weekly active purchasers" as a north-star and quantify its correlation with revenue. (This is [Case Study 03](../03-north-star-metric/).)
3. **Device funnel on real data.** This generator has no device effect, so the device split here is a template. On real data, if mobile does convert worse, the question is whether that is UX or a structurally different population. A natural next project for the [causal-inference-playbook](https://github.com/wavde/causal-inference-playbook).
