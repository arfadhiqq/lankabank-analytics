# LankaBank Analytics Platform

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
        +--> Dashboard (Metabase / Superset / Evidence)  <- Phase 7
 Orchestration: Dagster                 <- Phase 6
 CI: GitHub Actions (lint, tests, dbt build)  <- Phase 8
```

## Progress

- [x] Phase 1 - Source database in Docker
- [x] Phase 2 - Synthetic data generator + daily simulator
- [ ] Phase 3 - Incremental extract & load into DuckDB
- [ ] Phase 4 - dbt staging models + tests
- [ ] Phase 5 - Star schema marts, SCD2 snapshot, incremental fact
- [ ] Phase 6 - Orchestration
- [ ] Phase 7 - Dashboard
- [ ] Phase 8 - CI/CD, docs, demo video

## Quick start

```bash
cp .env.example .env
make up          # start Postgres (port 5433)
uv sync          # create the Python environment
make seed        # ~3,000 customers, 180 days, ~700k transactions (~20-40 s)
make simulate    # add one new business day
make psql        # explore the data (see source_db/explore.sql)
```

## Source data model (core schema)

| Table | Grain | Changes over time? |
|---|---|---|
| `branches` | one row per branch | rarely |
| `customers` | one row per customer | yes: segment, risk rating, city, phone (SCD2 material) |
| `accounts` | one row per account | yes: status ACTIVE -> DORMANT -> CLOSED |
| `loans` | one row per loan | yes: outstanding, days past due, NPL status |
| `transactions` | one row per transaction | no, append-only |

About 3% of customer records contain deliberately messy values (upper-case emails with spaces, `+94` phone formats, upper-case cities, missing emails) so the staging layer has real cleaning to do.
