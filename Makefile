# Shortcuts. Run `make help` to list them.
.PHONY: help up down reset-db seed simulate psql

help:
	@grep -E "^[a-z-]+:.*##" Makefile | sed "s/:.*##/ -/"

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
