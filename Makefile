.PHONY: help up down build logs migrate makemigration shell test lint format

help:
	@echo "ShopAuditBot — available commands:"
	@echo "  make up            Start all services (dev)"
	@echo "  make down          Stop all services"
	@echo "  make build         Rebuild Docker images"
	@echo "  make logs          Tail logs from all services"
	@echo "  make migrate       Apply Alembic migrations"
	@echo "  make makemigration msg='your message'  Create new migration"
	@echo "  make shell         Open Python shell inside bot container"
	@echo "  make test          Run test suite"
	@echo "  make lint          Run ruff linter"
	@echo "  make format        Run ruff formatter"

up:
	docker-compose up -d

down:
	docker-compose down

build:
	docker-compose build --no-cache

logs:
	docker-compose logs -f

migrate:
	docker-compose run --rm migrate

makemigration:
	docker-compose run --rm migrate alembic revision --autogenerate -m "$(msg)"

shell:
	docker-compose exec bot python

test:
	docker-compose run --rm bot pytest tests/ -v --cov=src --cov-report=term-missing

lint:
	docker-compose run --rm bot ruff check src/

format:
	docker-compose run --rm bot ruff format src/

prod-up:
	docker-compose -f docker-compose.prod.yml up -d

prod-down:
	docker-compose -f docker-compose.prod.yml down

prod-logs:
	docker-compose -f docker-compose.prod.yml logs -f
