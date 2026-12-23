# Shortcuts. Run `make help` to list them.
.PHONY: help up down reset-db seed simulate psql el el-full dbt docs pipeline day fresh dagster dashboard test lint

help:
	@grep -E "^[a-z-]+:.*##" Makefile | sed "s/:.*##/ -/"

# ---------- Phase 1-2: source ----------
up: ## start the source database
	docker compose up -d

down: ## stop containers (data is kept)
	docker compose down

reset-db: ## DELETE the database volume and start fresh
	docker compose down -v && docker compose up -d

seed: ## generate 180 days of history
	cd generator && uv run python generate_initial.py --customers 3000 --days 180 --reset

simulate: ## simulate one new business day
	cd generator && uv run python simulate_day.py

psql: ## open a SQL shell on the source database
	docker exec -it lankabank-source-db psql -U bank -d corebank

# ---------- Phase 3: extract & load ----------
el: ## incremental load Postgres -> DuckDB
	uv run python extract_load/extract_load.py

el-full: ## drop raw layer and reload everything
	uv run python extract_load/extract_load.py --full

# ---------- Phase 4-5: dbt ----------
dbt: ## dbt build (models + snapshot + tests)
	cd warehouse && uv run dbt build --profiles-dir .

docs: ## generate and serve dbt docs on http://localhost:8080
	cd warehouse && uv run dbt docs generate --profiles-dir . && uv run dbt docs serve --profiles-dir . --port 8080

pipeline: el dbt ## load + transform

day: simulate pipeline ## simulate one day, then run the whole pipeline

fresh: seed ## re-seed the source AND rebuild the warehouse from zero (snapshot history included)
	rm -f data/warehouse.duckdb data/warehouse.duckdb.wal
	$(MAKE) pipeline

# ---------- Phase 6-7 ----------
dagster: ## Dagster UI on http://localhost:3000
	DAGSTER_HOME=$(CURDIR)/.dagster uv run dagster dev -f orchestration/definitions.py

dashboard: ## Streamlit dashboard on http://localhost:8501
	uv run streamlit run dashboard/app.py

# ---------- Phase 8 ----------
test: ## python tests
	uv run pytest -v

lint: ## ruff lint
	uvx ruff check generator extract_load orchestration dashboard tests
