.PHONY: \
	up down restart logs-django_cmd open restart-backend restart-frontend \
	test-backend test-backend-clean test-frontend security-audit \
	makemigrations merge-migrations migrate seed ipython \
	lint lint-fix translate translate-missing \
	check-diff check-types generate-and-check-types \
	flush reset-db fallback

-include .env
export

docker_compose ?= docker-compose.yml
module ?= web
context ?=

docker_cmd ?= docker compose -f $(docker_compose)
django_cmd ?= uv run python web/manage.py
npm_cmd ?= npm --prefix front

# Docker
build:
	$(docker_cmd) build

up:
	$(docker_cmd) up -d

down:
	$(docker_cmd) down

restart:
	$(docker_cmd) down && $(docker_cmd) up -d

restart-backend:
	$(docker_cmd) restart carbure-django

restart-frontend:
	$(docker_cmd) restart carbure-frontend

open:
	open http://carbure.local:8090/

# Tests
test-backend:
	$(django_cmd) test --keepdb $(module)

test-backend-clean:
	$(django_cmd) test --noinput $(module)

test-frontend:
	$(npm_cmd) test

# Security
security-audit:
	$(docker_cmd) run --rm --no-deps carbure-trivy

# Backend
makemigrations:
	$(django_cmd) makemigrations

merge-migrations:
	$(django_cmd) makemigrations --merge

migrate:
	$(django_cmd) migrate

seed:
	$(django_cmd) create_sample_data $(app) $(if $(reset),--reset)

reset-db:
	$(django_cmd) create_sample_data --reset

ipython:
	$(django_cmd) shell --interface ipython

# Lint
lint:
	uv run ruff check .
	$(npm_cmd) run lint

lint-fix:
	uv run ruff check --fix .
	$(npm_cmd) run lint:fix

# Frontend
translate:
	$(npm_cmd) run translate

translate-missing:
	$(npm_cmd) run translate-missing -- $(context)

# Type checking
generate-and-check-types:
	$(django_cmd) spectacular --lang en --file api-schema.yaml
	$(npm_cmd) run generate-api
	$(npm_cmd) run check-diff
	$(npm_cmd) run check-types

check-diff:
	$(npm_cmd) run check-diff

check-types:
	$(npm_cmd) run check-types

flush:
	$(django_cmd) flush

fallback:
	uv run python fallback/generate.py
