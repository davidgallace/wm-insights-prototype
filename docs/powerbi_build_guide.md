# Power BI build guide — from `/marts` to a working report

Everything Power BI needs is already produced by the pipeline: a cleaned star schema
in `/marts` and a measure library in `dax_measures.md`. Assembling the `.pbix` takes
roughly an evening in Power BI Desktop (free download).

## 1 · Get data (Power Query)

`Get Data → Text/CSV` and load these seven files from `/marts`:

| Table | Role | Grain |
|---|---|---|
| `dim_date` | date dimension | month |
| `dim_client` | client dimension | client |
| `dim_rm` | RM dimension | relationship manager |
| `fact_client_month` | AUM snapshot (semi-additive) | client × month |
| `fact_flows` | NNM, contributions, withdrawals | client × month |
| `fact_revenue` | recurring + transaction fees | client × month |
| `fact_positions` | asset-class detail | client × month × asset class |

In Power Query, set column types explicitly (`month_end` → Date, amounts → Fixed
decimal). Optional but good practice: convert the file path into a **parameter**
(`Manage Parameters → SourceFolder`) so the source can be repointed without editing
queries — this is what makes the report portable between dev and a shared drive.

## 2 · Model view

Build a classic star:

```
dim_date[month_end]     1 ──── *  fact_client_month[month_end]
                        1 ──── *  fact_flows[month_end]
                        1 ──── *  fact_revenue[month_end]
                        1 ──── *  fact_positions[month_end]
dim_client[client_id]   1 ──── *  (same four fact tables)
dim_rm[rm_id]           1 ──── *  dim_client[rm_id]        (snowflaked on purpose)
```

All relationships single-direction, filtering from dimension to fact.
**Mark `dim_date` as the date table** (Table tools → Mark as date table) — the time
intelligence in the measure library depends on it.

## 3 · Measures

Create an empty measure table (`Enter Data → "Measures"`) and paste every measure
from [`dax_measures.md`](dax_measures.md). Set format strings: currency measures to
`#,0,,.0 "m"` or dynamic, percentages to `0.0%`, RoA to `0.0`.

The one modelling subtlety worth understanding before an interview question comes:
AUM is a **semi-additive snapshot** — it sums across clients but must take the *last
populated month* across time. That is why `Total AUM` anchors on `LASTNONBLANK`
rather than a plain `SUM`, and why `Avg AUM TTM` iterates months with `AVERAGEX`.

## 4 · Report pages (mirrors the HTML demo)

1. **Overview** — 6 KPI cards (`Total AUM`, `NNM YTD`, `NNM Rate (ann.) %`,
   `RoA (bps, TTM)`, `DPM Penetration %`, `Active Clients`); combo visual: clustered
   column `NNM` + `Market Effect` stacked, line `Total AUM` on secondary axis, by
   `dim_date[month_key]`; a text box for analyst commentary.
2. **Flows & Mix** — stacked column `NNM` by quarter and `dim_client[segment]`;
   100% stacked area of `Total AUM` by `mandate_type`; bar `NNM` by
   `dim_client[region]` (TTM via relative date filter); donut of latest asset mix
   from `fact_positions`.
3. **Relationship managers** — table of `dim_rm[rm_name]`, `Total AUM`,
   `Active Clients`, `NNM`, `Revenue TTM`, `RoA (bps, TTM)`; scatter with
   NNM-rate on x, RoA on y, size `Total AUM`.
4. **Data quality** — table visual on `marts/dq_report.csv` (load it as an eighth
   table, no relationships) plus the `Fee Imputation Rate %` card.

Add **slicers** for `booking_center` and `segment`, then `View → Sync slicers`
across pages 1–3.

## 5 · Governance touches (worth mentioning in interviews)

- **Row-level security**: `Modeling → Manage roles → New` — e.g. role *Zurich desk*
  with table filter `[booking_center] = "Zurich"` on `dim_client`. Test via
  *View as role*.
- **Refresh**: with the parameterised source from step 1, publishing to the Power BI
  Service and scheduling refresh is a one-time setup; for large fact tables, define
  `RangeStart`/`RangeEnd` parameters on `month_end` and enable incremental refresh.
- **Lineage**: keep the SQL cleaning rules (this repo's `sql/transform.sql`) as the
  single source of truth — the report should consume *cleaned* marts, never raw
  extracts.
