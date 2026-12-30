.PHONY: up down migrate seed test test-isolation

up:
	docker compose -f infra/docker-compose.yml up -d db opensearch vault

down:
	docker compose -f infra/docker-compose.yml down

migrate:
	cd backend && alembic upgrade head

seed:
	cd backend && python -m app.scripts.seed

test:
	cd backend && pytest -v

test-isolation:
	cd backend && pytest tests/isolation -v
