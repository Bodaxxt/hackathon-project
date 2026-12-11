COMPOSE = docker compose -f infra/docker-compose.yml -f infra/docker-compose.override.yml

.PHONY: up down logs api-shell web-shell db-migrate db-reset seed-demo seed-weather validate-engine test-api test-web lint-all

up:
	$(COMPOSE) up -d --build

down:
	$(COMPOSE) down

logs:
	$(COMPOSE) logs -f --tail=100

api-shell:
	$(COMPOSE) exec api /bin/bash

web-shell:
	$(COMPOSE) exec web /bin/sh

db-migrate:
	$(COMPOSE) exec api alembic upgrade head

db-reset:
	$(COMPOSE) down -v
	$(COMPOSE) up -d --build

seed-demo:
	$(COMPOSE) exec -T api python -m scripts.seed_demo

seed-weather:
	$(COMPOSE) exec -T api python -m scripts.seed_weather_fixtures

validate-engine:
	$(COMPOSE) exec -T api python -m scripts.validate_engine

test-api:
	$(COMPOSE) exec -T api pytest --cov=src/modules/auth --cov=src/modules/farms --cov-report=term-missing

test-web:
	pnpm --filter @swdias/web typecheck && pnpm --filter @swdias/web build

lint-all:
	$(COMPOSE) exec -T api ruff check src tests alembic
	$(COMPOSE) exec -T api black --check src tests alembic
	$(COMPOSE) exec -T api mypy src tests
	pnpm --filter @swdias/web lint
	pnpm --filter @swdias/web typecheck
	pnpm format:check
