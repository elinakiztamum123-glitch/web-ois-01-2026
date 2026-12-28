sync: deps up-d ## обновляем зависимости в .venv

deps: .venv/bin/python -m pip install -e . ## ставим зависимости

build: ## сборка образов
	docker compose build

up: ##
	docker compose up --build

up-d: ##
	docker compose up -d --build

down:
	docker compose down

stop:
	docker compose stop

restart:
	docker compose restart

ps:
	docker compose ps

exec:
	docker compose run --rm --no-deps api bash

pull:
	docker compose pull

# API

api-up:
	docker compose up -d api

# БД

bd-up:
	docker compose up -d bd

psql:
	docker compose exec db psql -U webois -d webois

migrate:
	docker compose exec api alembic upgrade head

migration:
	docker compose exec api alembic revision --autogenerate -m "$(m)"

db-seed:
	docker compose exec api python -m app.seed

db-drop:
	docker compose exec db psql -U webois -d webois -c "DROP SCHEMA public CASCADE; CREATE SCHEMA public;"

db-seed:
	docker compose exec api python -m app.seed

db-reset: db-drop migrate db-seed

# TESTS
TEST_DB_URL ?= postgresql+psycopg://webois:webois@db:5432/webois_test
PYTEST = docker compose exec -T -e DATABASE_URL=$(TEST_DB_URL) api python -m pytest --durations=5

.PHONY: test test-fast cov
test:
	$(PYTEST) $(a)

test-fast:
	$(PYTEST) -m "not slow" $(a)

cov:
	$(PYTEST) --cov=app --cov-report=term-missing $(a)

# FRONT

web-deps:
	cd web && npm install

web-logs:
	docker compose logs -f web

web-shell:
	docker compose exec web sh

web-sync:
	docker compose up -d --build --renew-anon-volumes web

web-lock:
	docker compose run --rm --no-deps web npm install --package-lock-only