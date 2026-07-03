"""
etl.py — Orchestrates the pipeline:  raw CSVs -> star schema -> marts -> exports.

  1. Executes sql/transform.sql (staging, data-quality report, cleaning, star schema)
  2. Builds analytical marts (aggregation cubes, RM league table, region flows)
  3. Computes headline KPIs as of the latest month
  4. Exports: marts/*.csv (Power BI sources)  +  docs/dashboard_data.json (web demo)

Run: python etl.py        (after generate_data.py)
"""

import json
from pathlib import Path

import duckdb

CON = duckdb.connect()
LATEST = "2026-06-30"


def run_transform() -> None:
    CON.execute(Path("sql/transform.sql").read_text())


def build_marts() -> dict:
    q = CON.execute

    # Cube 1: AUM / revenue / clients by month x centre x segment x mandate
    q("""CREATE OR REPLACE TABLE mart_cube_aum AS
         SELECT d.month_key, c.booking_center, c.segment, f.mandate_type,
                SUM(f.aum_chf)                    AS aum_chf,
                SUM(r.recurring_fee_chf)          AS recurring_rev_chf,
                SUM(r.transaction_fee_chf)        AS transaction_rev_chf,
                COUNT(DISTINCT f.client_id)       AS active_clients
         FROM fact_client_month f
         JOIN dim_client c USING (client_id)
         JOIN dim_date  d USING (month_end)
         LEFT JOIN fact_revenue r USING (month_end, client_id)
         GROUP BY 1,2,3,4 ORDER BY 1""")

    # Cube 2: NNM by month x centre x segment (attrition months included)
    q("""CREATE OR REPLACE TABLE mart_cube_nnm AS
         SELECT STRFTIME(f.month_end, '%Y-%m') AS month_key,
                c.booking_center, c.segment,
                SUM(f.nnm_chf)                        AS nnm_chf,
                COALESCE(SUM(f.contributions_chf), 0) AS contributions_chf,
                COALESCE(SUM(f.withdrawals_chf), 0)   AS withdrawals_chf
         FROM fact_flows f JOIN dim_client c USING (client_id)
         GROUP BY 1,2,3 ORDER BY 1""")

    # RM league table (trailing 12 months to latest)
    q(f"""CREATE OR REPLACE TABLE mart_rm_league AS
         WITH aum_latest AS (
           SELECT c.rm_id, SUM(f.aum_chf) AS aum_chf, COUNT(DISTINCT f.client_id) AS clients
           FROM fact_client_month f JOIN dim_client c USING (client_id)
           WHERE f.month_end = DATE '{LATEST}' GROUP BY 1),
         t12 AS (
           SELECT c.rm_id,
                  SUM(r.recurring_fee_chf + r.transaction_fee_chf) AS rev_12m
           FROM fact_revenue r JOIN dim_client c USING (client_id)
           WHERE r.month_end > DATE '{LATEST}' - INTERVAL 12 MONTH GROUP BY 1),
         avg_aum AS (
           SELECT c.rm_id, SUM(f.aum_chf) / 12.0 AS avg_aum_12m
           FROM fact_client_month f JOIN dim_client c USING (client_id)
           WHERE f.month_end > DATE '{LATEST}' - INTERVAL 12 MONTH GROUP BY 1),
         nnm AS (
           SELECT c.rm_id, SUM(f.nnm_chf) AS nnm_12m
           FROM fact_flows f JOIN dim_client c USING (client_id)
           WHERE f.month_end > DATE '{LATEST}' - INTERVAL 12 MONTH GROUP BY 1)
         SELECT rm.rm_id, rm.rm_name, rm.desk_name, rm.booking_center,
                COALESCE(a.aum_chf, 0)                       AS aum_chf,
                COALESCE(a.clients, 0)                       AS clients,
                COALESCE(n.nnm_12m, 0)                       AS nnm_12m_chf,
                COALESCE(t.rev_12m, 0)                       AS rev_12m_chf,
                ROUND(1e4 * COALESCE(t.rev_12m, 0) / NULLIF(v.avg_aum_12m, 0), 1) AS roa_bps_12m
         FROM dim_rm rm
         LEFT JOIN aum_latest a USING (rm_id) LEFT JOIN t12 t USING (rm_id)
         LEFT JOIN avg_aum v USING (rm_id)    LEFT JOIN nnm n USING (rm_id)
         ORDER BY aum_chf DESC""")

    # Region flows (trailing 12m) + desk-level quarterly NNM (trend diagnostics)
    q(f"""CREATE OR REPLACE TABLE mart_region_12m AS
         SELECT c.region, SUM(f.nnm_chf) AS nnm_12m_chf
         FROM fact_flows f JOIN dim_client c USING (client_id)
         WHERE f.month_end > DATE '{LATEST}' - INTERVAL 12 MONTH
         GROUP BY 1 ORDER BY 2 DESC""")
    q("""CREATE OR REPLACE TABLE mart_desk_quarterly AS
         SELECT r.desk_name, d.year_quarter, SUM(f.nnm_chf) AS nnm_chf
         FROM fact_flows f
         JOIN dim_client c USING (client_id) JOIN dim_rm r USING (rm_id)
         JOIN dim_date d ON d.month_end = f.month_end
         GROUP BY 1,2 ORDER BY 1,2""")
    q(f"""CREATE OR REPLACE TABLE mart_asset_mix AS
         SELECT c.booking_center, p.asset_class, SUM(p.market_value_chf) AS mv_chf
         FROM fact_positions p JOIN dim_client c USING (client_id)
         WHERE p.month_end = DATE '{LATEST}' GROUP BY 1,2""")

    return {t: CON.execute(f"SELECT * FROM {t}").df()
            for t in ["mart_cube_aum", "mart_cube_nnm", "mart_rm_league",
                      "mart_region_12m", "mart_desk_quarterly", "mart_asset_mix", "dq_report"]}


def kpis() -> dict:
    def one(sql):  # scalar helper
        return CON.execute(sql).fetchone()[0]

    aum_now  = one(f"SELECT SUM(aum_chf) FROM fact_client_month WHERE month_end = DATE '{LATEST}'")
    aum_dec  = one("SELECT SUM(aum_chf) FROM fact_client_month WHERE month_end = DATE '2025-12-31'")
    nnm_ytd  = one("SELECT SUM(nnm_chf) FROM fact_flows WHERE month_end BETWEEN DATE '2026-01-01' AND DATE '2026-06-30'")
    rev_ttm  = one(f"SELECT SUM(recurring_fee_chf + transaction_fee_chf) FROM fact_revenue WHERE month_end > DATE '{LATEST}' - INTERVAL 12 MONTH")
    avg_aum  = one(f"SELECT SUM(aum_chf)/12 FROM fact_client_month WHERE month_end > DATE '{LATEST}' - INTERVAL 12 MONTH")
    dpm_now  = one(f"SELECT SUM(CASE WHEN mandate_type='Discretionary' THEN aum_chf END)/SUM(aum_chf) FROM fact_client_month WHERE month_end = DATE '{LATEST}'")
    dpm_24m  = one("SELECT SUM(CASE WHEN mandate_type='Discretionary' THEN aum_chf END)/SUM(aum_chf) FROM fact_client_month WHERE month_end = DATE '2024-06-30'")
    top10    = one(f"""WITH r AS (SELECT client_id, SUM(aum_chf) a FROM fact_client_month
                       WHERE month_end = DATE '{LATEST}' GROUP BY 1 ORDER BY a DESC LIMIT 10)
                       SELECT SUM(a) FROM r""")
    zrh_nnm  = one(f"""SELECT SUM(f.nnm_chf) FROM fact_flows f JOIN dim_client c USING (client_id)
                       WHERE c.booking_center='Zurich' AND f.month_end > DATE '{LATEST}' - INTERVAL 12 MONTH""")
    gva_nnm  = one(f"""SELECT SUM(f.nnm_chf) FROM fact_flows f JOIN dim_client c USING (client_id)
                       WHERE c.booking_center='Geneva' AND f.month_end > DATE '{LATEST}' - INTERVAL 12 MONTH""")
    zrh_aum  = one(f"SELECT SUM(f.aum_chf) FROM fact_client_month f JOIN dim_client c USING (client_id) WHERE c.booking_center='Zurich' AND f.month_end = DATE '{LATEST}'")
    gva_aum  = one(f"SELECT SUM(f.aum_chf) FROM fact_client_month f JOIN dim_client c USING (client_id) WHERE c.booking_center='Geneva' AND f.month_end = DATE '{LATEST}'")
    latam    = CON.execute("""SELECT year_quarter, nnm_chf FROM mart_desk_quarterly
                              WHERE desk_name LIKE '%Latin America%' AND year_quarter >= '2025-Q3'
                              ORDER BY 1""").fetchall()
    clients  = one(f"SELECT COUNT(DISTINCT client_id) FROM fact_client_month WHERE month_end = DATE '{LATEST}'")

    return {
        "as_of": LATEST,
        "aum_total": aum_now, "aum_ytd_growth_pct": 100 * (aum_now / aum_dec - 1),
        "nnm_ytd": nnm_ytd, "market_effect_ytd": (aum_now - aum_dec) - nnm_ytd,
        "nnm_ytd_annualised_rate_pct": 100 * nnm_ytd * 2 / aum_dec,
        "roa_ttm_bps": 1e4 * rev_ttm / avg_aum,
        "dpm_penetration_pct": 100 * dpm_now, "dpm_penetration_24m_ago_pct": 100 * dpm_24m,
        "top10_concentration_pct": 100 * top10 / aum_now,
        "active_clients": clients,
        "zrh_nnm_rate_ttm_pct": 100 * zrh_nnm / zrh_aum, "gva_nnm_rate_ttm_pct": 100 * gva_nnm / gva_aum,
        "latam_quarterly_nnm": {q_: v for q_, v in latam},
    }


if __name__ == "__main__":
    run_transform()
    marts = build_marts()
    k = kpis()

    Path("marts").mkdir(exist_ok=True)
    for dim in ["dim_client", "dim_rm", "dim_date",
                "fact_client_month", "fact_flows", "fact_revenue", "fact_positions"]:
        CON.execute(f"COPY {dim} TO 'marts/{dim}.csv' (HEADER)")
    for name, df in marts.items():
        df.to_csv(f"marts/{name}.csv", index=False)

    payload = {"kpis": k, "dq": marts["dq_report"].to_dict("records"),
               "cube_aum": marts["mart_cube_aum"].to_dict("records"),
               "cube_nnm": marts["mart_cube_nnm"].to_dict("records"),
               "rm_league": marts["mart_rm_league"].to_dict("records"),
               "region_12m": marts["mart_region_12m"].to_dict("records"),
               "asset_mix": marts["mart_asset_mix"].to_dict("records")}
    Path("docs").mkdir(exist_ok=True)
    def _clean(o):
        if isinstance(o, float) and o != o:      # NaN guard
            return None
        if isinstance(o, dict):
            return {k: _clean(v) for k, v in o.items()}
        if isinstance(o, list):
            return [_clean(v) for v in o]
        return o
    Path("docs/dashboard_data.json").write_text(json.dumps(_clean(payload), default=str))

    print(json.dumps(k, indent=2, default=str))
    print("\nDQ report:")
    print(marts["dq_report"].to_string(index=False))
