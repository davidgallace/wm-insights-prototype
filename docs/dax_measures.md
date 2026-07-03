# DAX measure library — WM Management Information model

Measures for the star schema in `/marts` (see `powerbi_build_guide.md` for the model).
Convention: `dim_date[month_end]` is marked as the date table; facts relate to
`dim_client[client_id]` and `dim_date[month_end]`.

The critical modelling point: **AUM is a semi-additive snapshot** (it sums across
clients but *not* across months), while **flows and revenue are fully additive**.
Every AUM measure therefore anchors on the last populated snapshot in filter context.

```dax
-- ============================================================ AUM (semi-additive)
Total AUM :=
CALCULATE (
    SUM ( fact_client_month[aum_chf] ),
    LASTNONBLANK ( dim_date[month_end], CALCULATE ( SUM ( fact_client_month[aum_chf] ) ) )
)

AUM PY := CALCULATE ( [Total AUM], SAMEPERIODLASTYEAR ( dim_date[month_end] ) )

AUM YoY % := DIVIDE ( [Total AUM] - [AUM PY], [AUM PY] )        -- format: 0.0%

Opening AUM (Year) :=                        -- December close of the prior year
CALCULATE ( [Total AUM], PREVIOUSMONTH ( STARTOFYEAR ( dim_date[month_end] ) ) )

-- ============================================================ Flows
NNM := SUM ( fact_flows[nnm_chf] )

NNM YTD := CALCULATE ( [NNM], DATESYTD ( dim_date[month_end] ) )

NNM Rate (ann.) % :=                         -- annualised on opening AUM
VAR MonthsElapsed = MONTH ( MAX ( dim_date[month_end] ) )
RETURN DIVIDE ( [NNM YTD] * DIVIDE ( 12, MonthsElapsed ), [Opening AUM (Year)] )

Market Effect :=                             -- ΔAUM not explained by client flows
VAR OpeningAUM = CALCULATE ( [Total AUM], PREVIOUSMONTH ( dim_date[month_end] ) )
RETURN [Total AUM] - OpeningAUM - [NNM]

-- ============================================================ Revenue & margin
Total Revenue := SUM ( fact_revenue[recurring_fee_chf] ) + SUM ( fact_revenue[transaction_fee_chf] )

Revenue TTM :=
CALCULATE ( [Total Revenue],
    DATESINPERIOD ( dim_date[month_end], MAX ( dim_date[month_end] ), -12, MONTH ) )

Avg AUM TTM :=
AVERAGEX (
    DATESINPERIOD ( dim_date[month_end], MAX ( dim_date[month_end] ), -12, MONTH ),
    [Total AUM] )

RoA (bps, TTM) := DIVIDE ( [Revenue TTM], [Avg AUM TTM] ) * 10000   -- format: 0.0

Recurring Revenue Share % :=
DIVIDE ( SUM ( fact_revenue[recurring_fee_chf] ), [Total Revenue] )

-- ============================================================ Book composition
Active Clients :=
CALCULATE (
    DISTINCTCOUNT ( fact_client_month[client_id] ),
    LASTNONBLANK ( dim_date[month_end], CALCULATE ( SUM ( fact_client_month[aum_chf] ) ) )
)

DPM Penetration % :=
DIVIDE (
    CALCULATE ( [Total AUM], fact_client_month[mandate_type] = "Discretionary" ),
    [Total AUM] )

Top-10 Concentration % :=
VAR Top10 = SUMX ( TOPN ( 10, VALUES ( dim_client[client_id] ), [Total AUM] ), [Total AUM] )
RETURN DIVIDE ( Top10, [Total AUM] )

Attrited Clients :=                          -- had assets last month, zero now
COUNTROWS (
    FILTER (
        VALUES ( dim_client[client_id] ),
        [Total AUM] = 0
            && CALCULATE ( [Total AUM], PREVIOUSMONTH ( dim_date[month_end] ) ) > 0 ) )

-- ============================================================ Data-quality KPI
Fee Imputation Rate % :=
DIVIDE (
    CALCULATE ( COUNTROWS ( fact_revenue ), fact_revenue[fee_imputed] = TRUE () ),
    COUNTROWS ( fact_revenue ) )
```

Notes for review: `LASTNONBLANK` (rather than `LASTDATE`) keeps AUM correct when a
filter context ends mid-quarter or a slice has gaps; `DIVIDE` is used throughout to
avoid divide-by-zero; time intelligence assumes a contiguous marked date table.
