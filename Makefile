# Comandos del proyecto. `make help` lista todo.
SHELL := /bin/bash

# Las variables salen de .env. `help` y `reset` funcionan sin él.
-include .env
export

ENV_FREE_GOALS := help reset hooks setup
ifneq (,$(filter-out $(ENV_FREE_GOALS),$(or $(MAKECMDGOALS),help)))
ifeq (,$(wildcard .env))
$(error Falta .env: corré `cp .env.example .env`)
endif
endif

API := apps/api

.PHONY: help hooks setup e2e install infra storage seed admin gen-client check-client test-db migrate migrate-test dev api web test lint reset docker-api

help: ## Lista los comandos
	@grep -hE '^[a-z-]+:.*## ' $(firstword $(MAKEFILE_LIST)) | awk -F':.*## ' '{printf "  make %-13s %s\n", $$1, $$2}'

hooks: ## Instala los hooks de git (una vez por clon)
	git config --unset-all core.hooksPath || true
	uvx pre-commit@4.7.0 install --hook-type pre-commit --hook-type commit-msg

setup: ## Arma una tienda nueva en un fork: nombre, marca, contacto, seed y admin (docs/new-client.md)
	uv run --project $(API) python scripts/setup_store.py

install: ## Instala dependencias de Python y JS
	cd $(API) && uv sync
	npm install

infra: ## Levanta Postgres, el almacenamiento S3 y Mailpit y espera a que estén sanos
	docker compose up -d --wait

storage: infra ## Crea el bucket de imágenes si no existe
	cd $(API) && uv run python -m app.cli ensure-bucket

migrate: infra ## Aplica las migraciones a la base de desarrollo
	cd $(API) && uv run alembic upgrade head

seed: migrate storage ## Carga los datos iniciales de config/seed.toml (se puede repetir)
	cd $(API) && uv run python -m app.cli seed

admin: migrate ## Crea la cuenta del admin y le manda la invitación: make admin EMAIL=…
	@if [ -z "$(EMAIL)" ]; then echo "Uso: make admin EMAIL=dueño@ejemplo.com" >&2; exit 2; fi
	cd $(API) && uv run python -m app.cli create-admin "$(EMAIL)"

gen-client: ## Regenera el cliente TypeScript desde el OpenAPI de la API
	cd $(API) && uv run python -m app.cli openapi > ../../packages/api-client/openapi.json
	npm run generate -w @catalog/api-client

# Regenera y compara con lo commiteado. Usa git status (y no git diff) para ver
# también archivos nuevos sin trackear. Deja los archivos regenerados en disco.
check-client: gen-client ## Falla si el cliente generado no está al día (lo regenera)
	@if [ -n "$$(git status --porcelain -- packages/api-client)" ]; then \
		msg="El cliente generado no está al día con el OpenAPI de la API. Regenerá el cliente con \`make gen-client\` y commitealo."; \
		git status --porcelain -- packages/api-client; \
		git --no-pager diff --stat -- packages/api-client; \
		git --no-pager diff -- packages/api-client; \
		if [ -n "$$GITHUB_ACTIONS" ]; then echo "::error title=Cliente desactualizado::$$msg"; fi; \
		echo "$$msg" >&2; \
		exit 1; \
	fi
	@echo "El cliente generado está al día."

test-db: infra ## Crea la base de tests si no existe
	@docker compose exec -T db psql -U $(POSTGRES_USER) -d $(POSTGRES_DB) -tAc \
		"SELECT 1 FROM pg_database WHERE datname = '$(POSTGRES_TEST_DB)'" | grep -q 1 \
		|| docker compose exec -T db createdb -U $(POSTGRES_USER) $(POSTGRES_TEST_DB)

migrate-test: test-db ## Aplica las migraciones a la base de tests
	cd $(API) && uv run alembic -x database_url=$(TEST_DATABASE_URL) upgrade head

dev: install migrate storage ## Levanta todo: infraestructura, API y web (Ctrl+C corta)
	@echo "Web: http://localhost:3000  ·  en la red: http://$$(node -p "Object.values(require('os').networkInterfaces()).flat().find(n => n.family === 'IPv4' && !n.internal)?.address ?? 'localhost'"):3000"
	@echo "Emails (Mailpit): http://localhost:$${MAILPIT_UI_PORT:-8025}"
	@# Al cortar: se desactivan los traps y la shell ignora TERM antes de
	@# avisarle al grupo, así la señal no vuelve a disparar el trap en bucle.
	@trap 'trap - INT EXIT; trap "" TERM; kill 0 2>/dev/null; wait; exit 0' INT TERM EXIT; \
	$(MAKE) --no-print-directory api & \
	$(MAKE) --no-print-directory web & \
	wait

api: ## Solo la API, con recarga automática
	cd $(API) && uv run uvicorn app.main:create_app --factory --reload --host 0.0.0.0 --port 8000

web: ## Solo la web, con recarga automática
	npm run dev -w @catalog/web

test: migrate-test ## Corre todos los tests de la API y la web
	cd $(API) && uv run pytest
	cd $(API) && uv run pytest -c pyproject.toml ../../scripts/tests
	npm test -w @catalog/web

e2e: ## Test de punta a punta con Playwright (con `make seed` y `make dev` corriendo con las variables del README)
	npm run test:e2e -w @catalog/web

lint: ## Revisa estilo y tipos de la API y la web (lo mismo que la CI)
	cd $(API) && uv run ruff check . && uv run ruff format --check . && uv run mypy app tests alembic \
		&& uv run ruff check ../../scripts && uv run ruff format --check ../../scripts && uv run mypy ../../scripts
	npm run format:check
	npm run lint -w @catalog/web
	npm run typecheck -w @catalog/web

docker-api: ## Construye la imagen de producción de la API
	docker build -f $(API)/Dockerfile --target prod -t catalog-api .

reset: ## Borra los datos de Postgres y del almacenamiento (arranca de cero)
	docker compose down -v
