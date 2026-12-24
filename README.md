![CI](https://github.com/arfadhiqq/lankabank-analytics/actions/workflows/ci.yml/badge.svg)

# LankaBank Analytics Platform

```mermaid
flowchart LR
  SIM["Simulator<br/>generate_initial.py / simulate_day.py"] --> PG["Postgres<br/>core banking OLTP"]
  PG -->|"Incremental extract/load<br/>watermarks + idempotency"| RAW["DuckDB raw<br/>append-only row versions"]
  RAW --> STG["dbt staging views<br/>cleaned latest source versions"]
  STG --> SNAP["dbt snapshot<br/>customer SCD Type 2 history"]
  STG --> MARTS["dbt marts<br/>dimensions + facts"]
  SNAP --> MARTS
  MARTS --> RPT["Reporting marts<br/>rpt_branch_daily / rpt_loan_portfolio"]
  RPT --> DASH["Streamlit dashboard<br/>reporting marts"]
  MARTS -->|"Current customer segments"| DASH
  DAG["Dagster<br/>daily 19:00 Asia/Colombo"] -. orchestrates .-> SIM
  DAG -. orchestrates .-> RAW
  DAG -. orchestrates .-> MARTS
  CI["GitHub Actions<br/>push to main + pull requests"] -. runs seed, EL, dbt build, pytest .-> MARTS
```

An end-to-end analytics platform for a **synthetic Sri Lankan bank**, built only with free, open-source tools on a laptop.

> All data is generated. No real customer or bank data is used.

## Architecture (target)

```
 Postgres (core banking, OLTP)          <- Phase 1-2  synthetic data + daily simulation
        |  incremental extract (Python)
        v
 DuckDB  raw schema                     <- Phase 3
        |  dbt: staging -> intermediate -> marts (+ snapshots / SCD2, tests, docs)
        v
 DuckDB  marts (star schema)            <- Phase 4-5
        |
        +--> Dashboard (Streamlit)      <- Phase 7
 Orchestration: Dagster                 <- Phase 6
 CI: GitHub Actions (lint, tests, dbt build)  <- Phase 8
```

## Progress

- [x] Phase 1 - Source database in Docker
- [x] Phase 2 - Synthetic data generator + daily simulator
- [x] Phase 3 - Incremental extract & load into DuckDB
- [x] Phase 4 - dbt staging models + tests
- [x] Phase 5 - Star schema marts, SCD2 snapshot, incremental fact
- [x] Phase 6 - Orchestration (Dagster)
- [x] Phase 7 - Dashboard (Streamlit)
- [x] Phase 8 - CI (GitHub Actions), tests
- [ ] Demo video + screenshots

## Quick start

```bash
cp .env.example .env
make up          # start Postgres (port 5433)
uv sync          # create the Python environment
make seed        # ~3,000 customers, 180 days, ~700k transactions (~20-40 s)
make simulate    # add one new business day
make psql        # explore the data (see source_db/explore.sql)
make pipeline    # extract/load -> dbt build (models, SCD2 snapshot, 50+ tests)
make day         # simulate a day + run the pipeline (repeat to grow history)
make dashboard   # http://localhost:8501
make dagster     # http://localhost:3000  (orchestrated, scheduled daily 19:00)
make docs        # dbt docs + lineage graph on http://localhost:8080
make test        # pytest: counts, idempotency, exact decimals
make fresh       # re-seed source and rebuild the warehouse from zero
```

## Warehouse layers (dbt)

| Layer | Models | Materialisation |
|---|---|---|
| staging | `stg_core__*`: latest version per key, cleaned emails/phones/cities | view |
| snapshots | `snap_customers`: SCD Type 2 history | snapshot |
| marts | `dim_date`, `dim_branch`, `dim_customer` (SCD2), `dim_account`, `fct_transactions` (incremental), `fct_loans` | table |
| reports | `rpt_branch_daily`, `rpt_loan_portfolio` | table |

Data quality: generic tests (unique, not_null, relationships, accepted_values), singular tests
(one current version per customer, no overlapping SCD2 versions, fact-to-source reconciliation),
a dbt unit test for the cleaning logic, and source freshness checks.

## Source data model (core schema)

| Table | Grain | Changes over time? |
|---|---|---|
| `branches` | one row per branch | rarely |
| `customers` | one row per customer | yes: segment, risk rating, city, phone (SCD2 material) |
| `accounts` | one row per account | yes: status ACTIVE -> DORMANT -> CLOSED |
| `loans` | one row per loan | yes: outstanding, days past due, NPL status |
| `transactions` | one row per transaction | no, append-only |

About 3% of customer records contain deliberately messy values (upper-case emails with spaces, `+94` phone formats, upper-case cities, missing emails) so the staging layer has real cleaning to do.
