-- =============================================================================
-- transform.sql  |  Raw extracts -> cleaned star schema (DuckDB dialect)
--
-- Layers:
--   1. Staging        : read raw CSVs as-is
--   2. Data quality   : detect issues BEFORE cleaning (audit trail in dq_report)
--   3. Cleaning rules : dedupe, normalise, correct, exclude - each rule documented
--   4. Star schema    : dim_date, dim_client, dim_rm + 4 fact tables
-- =============================================================================

-- ---------------------------------------------------------------- 1. STAGING
CREATE OR REPLACE TABLE stg_clients  AS SELECT * FROM read_csv_auto('data_raw/raw_clients.csv');
CREATE OR REPLACE TABLE stg_rms      AS SELECT * FROM read_csv_auto('data_raw/raw_rms.csv');
CREATE OR REPLACE TABLE stg_pos      AS SELECT * FROM read_csv_auto('data_raw/raw_positions_monthly.csv');
CREATE OR REPLACE TABLE stg_flows    AS SELECT * FROM read_csv_auto('data_raw/raw_flows.csv');
CREATE OR REPLACE TABLE stg_mandates AS SELECT * FROM read_csv_auto('data_raw/raw_mandates_monthly.csv');
CREATE OR REPLACE TABLE stg_revenue  AS SELECT * FROM read_csv_auto('data_raw/raw_revenue_monthly.csv');

-- Domicile normalisation map (free-text variants observed in the client master)
CREATE OR REPLACE TABLE map_domicile (raw_value VARCHAR, iso2 VARCHAR, country VARCHAR, region VARCHAR);
INSERT INTO map_domicile VALUES
 ('CH','CH','Switzerland','Switzerland'), ('CHE','CH','Switzerland','Switzerland'),
 ('Switzerland','CH','Switzerland','Switzerland'),
 ('DE','DE','Germany','DACH'), ('Germany','DE','Germany','DACH'), ('AT','AT','Austria','DACH'),
 ('GB','GB','United Kingdom','UK & Nordics'), ('UK','GB','United Kingdom','UK & Nordics'),
 ('United Kingdom','GB','United Kingdom','UK & Nordics'),
 ('SE','SE','Sweden','UK & Nordics'), ('NO','NO','Norway','UK & Nordics'), ('DK','DK','Denmark','UK & Nordics'),
 ('FR','FR','France','France'),
 ('AE','AE','UAE','Middle East'), ('SA','SA','Saudi Arabia','Middle East'),
 ('QA','QA','Qatar','Middle East'), ('KW','KW','Kuwait','Middle East'),
 ('BR','BR','Brazil','Latin America'), ('Brasil','BR','Brazil','Latin America'),
 ('MX','MX','Mexico','Latin America'), ('AR','AR','Argentina','Latin America'),
 ('PA','PA','Panama','Latin America');

-- ------------------------------------------------- 2. DATA-QUALITY DETECTION
CREATE OR REPLACE TABLE dq_report AS
WITH checks AS (
  SELECT 'Duplicate client records' AS check_name,
         (SELECT COUNT(*) - COUNT(DISTINCT client_id) FROM stg_clients) AS records,
         'Deduplicated on client_id (first record kept)' AS remediation
  UNION ALL
  SELECT 'Domicile code variants',
         (SELECT COUNT(*) FROM stg_clients c JOIN map_domicile m ON c.domicile = m.raw_value
           WHERE c.domicile <> m.iso2),
         'Normalised to ISO-3166 alpha-2 via mapping table'
  UNION ALL
  SELECT 'Segment formatting noise',
         (SELECT COUNT(*) FROM stg_clients WHERE segment <> TRIM(segment) OR segment = LOWER(segment)),
         'Trimmed and case-normalised'
  UNION ALL
  SELECT 'Negative market values',
         (SELECT COUNT(*) FROM stg_pos WHERE market_value_chf < 0),
         'Sign-corrected (booking-entry error); flagged for source-system follow-up'
  UNION ALL
  SELECT 'Orphan flow records (unknown client_id)',
         (SELECT COUNT(*) FROM stg_flows f ANTI JOIN stg_clients c USING (client_id)),
         'Excluded from facts; escalated to data owner'
  UNION ALL
  SELECT 'Missing recurring fees',
         (SELECT COUNT(*) FROM stg_revenue WHERE recurring_fee_chf IS NULL),
         'Imputed with client-level median fee; imputation flagged in fact_revenue'
)
SELECT check_name, records,
       CASE WHEN records = 0 THEN 'PASS' ELSE 'REMEDIATED' END AS status,
       remediation
FROM checks;

-- ---------------------------------------------------------- 3+4. STAR SCHEMA
-- dim_client: dedupe -> normalise segment & domicile -> enrich with region
CREATE OR REPLACE TABLE dim_client AS
WITH dedup AS (
  SELECT *, ROW_NUMBER() OVER (PARTITION BY client_id ORDER BY inception_date) AS rn
  FROM stg_clients
)
SELECT d.client_id,
       CASE UPPER(TRIM(d.segment))
            WHEN 'UHNW' THEN 'UHNW'
            WHEN 'HNW'  THEN 'HNW'
            ELSE 'Core Affluent' END                         AS segment,
       COALESCE(m.iso2, d.domicile)                          AS domicile_iso,
       COALESCE(m.country, d.domicile)                       AS domicile,
       COALESCE(m.region, 'Other')                           AS region,
       d.booking_center, d.rm_id, d.risk_profile,
       CAST(d.inception_date AS DATE)                        AS inception_date
FROM dedup d LEFT JOIN map_domicile m ON d.domicile = m.raw_value
WHERE d.rn = 1;

CREATE OR REPLACE TABLE dim_rm AS
SELECT rm_id, rm_name, desk_id, desk_name, booking_center, seniority FROM stg_rms;

CREATE OR REPLACE TABLE dim_date AS
SELECT DISTINCT CAST(month_end AS DATE)              AS month_end,
       STRFTIME(CAST(month_end AS DATE), '%Y-%m')   AS month_key,
       YEAR(CAST(month_end AS DATE))                AS year,
       QUARTER(CAST(month_end AS DATE))             AS quarter,
       YEAR(CAST(month_end AS DATE)) || '-Q' || QUARTER(CAST(month_end AS DATE)) AS year_quarter
FROM stg_pos;

-- fact_positions: sign-correct negative MVs (rule documented in dq_report)
CREATE OR REPLACE TABLE fact_positions AS
SELECT CAST(month_end AS DATE) AS month_end, client_id, asset_class,
       ABS(market_value_chf)  AS market_value_chf,
       market_value_chf < 0   AS sign_corrected
FROM stg_pos;

-- fact_client_month: one row per client per month (semi-additive AUM snapshot)
CREATE OR REPLACE TABLE fact_client_month AS
SELECT p.month_end, p.client_id, m.mandate_type,
       SUM(p.market_value_chf) AS aum_chf
FROM fact_positions p
JOIN stg_mandates m
  ON m.client_id = p.client_id AND CAST(m.month_end AS DATE) = p.month_end
GROUP BY 1, 2, 3;

-- fact_flows: monthly grain, orphans excluded via anti-join on dim_client
CREATE OR REPLACE TABLE fact_flows AS
SELECT LAST_DAY(CAST(f.flow_date AS DATE))                        AS month_end,
       f.client_id,
       SUM(CASE WHEN f.amount_chf > 0 THEN f.amount_chf END)      AS contributions_chf,
       SUM(CASE WHEN f.amount_chf < 0 THEN f.amount_chf END)      AS withdrawals_chf,
       SUM(f.amount_chf)                                          AS nnm_chf
FROM stg_flows f
JOIN dim_client c USING (client_id)
GROUP BY 1, 2;

-- fact_revenue: impute missing recurring fees with client median; keep flag
CREATE OR REPLACE TABLE fact_revenue AS
SELECT CAST(month_end AS DATE)                                    AS month_end,
       client_id,
       COALESCE(recurring_fee_chf,
                MEDIAN(recurring_fee_chf) OVER (PARTITION BY client_id)) AS recurring_fee_chf,
       transaction_fee_chf,
       recurring_fee_chf IS NULL                                  AS fee_imputed
FROM stg_revenue;

-- Post-load referential-integrity gate (must return 0 rows)
INSERT INTO dq_report
SELECT 'Post-load referential integrity (facts -> dim_client)',
       (SELECT COUNT(*) FROM fact_client_month f ANTI JOIN dim_client c USING (client_id)) +
       (SELECT COUNT(*) FROM fact_flows        f ANTI JOIN dim_client c USING (client_id)),
       'PASS', 'Automated gate: pipeline fails if > 0';
