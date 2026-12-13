# SmaugProject — backend uchun Makefile (Linux server va lokal ishlab chiqish)
# Barcha buyruqlar: make help

SHELL := /bin/bash
.DEFAULT_GOAL := help

PYTHON_BIN ?= python3
VENV       ?= .venv
BIN        := $(VENV)/bin
PY         := $(BIN)/python

# Production compose: deploy/.env shu papkadan o'qiladi
COMPOSE     := docker compose --project-directory deploy -f deploy/docker-compose.yml
COMPOSE_DEV := docker compose -f deploy/docker-compose.dev.yml
BACKUP_DIR  ?= backups
STAMP       := $(shell date +%Y%m%d_%H%M%S)

##@ Yordam

.PHONY: help
help: ## Barcha buyruqlar ro'yxati
	@awk 'BEGIN {FS = ":.*##"; printf "\nIshlatish: make \033[36m<buyruq>\033[0m\n"} /^[a-zA-Z_-]+:.*##/ { printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2 } /^##@/ { printf "\n\033[1m%s\033[0m\n", substr($$0, 5) }' $(MAKEFILE_LIST)

##@ Lokal ishlab chiqish

.PHONY: install
install: ## Virtual muhit yaratish va paketlarni o'rnatish
	test -d $(VENV) || $(PYTHON_BIN) -m venv $(VENV)
	$(PY) -m pip install --upgrade pip
	$(PY) -m pip install -r requirements-dev.txt
	test -f .env || cp .env.example .env

.PHONY: db-up
db-up: ## Lokal PostgreSQL va Redis'ni ishga tushirish (Docker)
	$(COMPOSE_DEV) up -d

.PHONY: db-down
db-down: ## Lokal PostgreSQL va Redis'ni to'xtatish
	$(COMPOSE_DEV) down

.PHONY: run
run: ## API'ni hot reload bilan ishga tushirish (http://127.0.0.1:8000/docs)
	$(BIN)/fastapi dev app/main.py

##@ Migratsiyalar (lokal)

.PHONY: migrate
migrate: ## Migratsiyalarni bajarish (alembic upgrade head)
	$(BIN)/alembic upgrade head

.PHONY: migration
migration: ## Yangi migratsiya yaratish: make migration m="izoh"
	@test -n "$(m)" || { echo 'Izoh kerak: make migration m="izoh"'; exit 1; }
	$(BIN)/alembic revision --autogenerate -m "$(m)"

.PHONY: downgrade
downgrade: ## Oxirgi migratsiyani qaytarish
	$(BIN)/alembic downgrade -1

##@ Sifat tekshiruvlari

.PHONY: test
test: ## Testlar (pytest)
	$(BIN)/pytest

.PHONY: lint
lint: ## Ruff lint va format tekshiruvi
	$(BIN)/ruff check .
	$(BIN)/ruff format --check .

.PHONY: format
format: ## Kodni avtomatik formatlash va tuzatish
	$(BIN)/ruff format .
	$(BIN)/ruff check --fix .

.PHONY: typecheck
typecheck: ## Tip tekshiruvi (mypy)
	$(BIN)/mypy app

.PHONY: check
check: lint typecheck test ## Hammasi: lint + mypy + testlar (push'dan oldin)

##@ Deploy (Docker, server)

.PHONY: env
env: ## deploy/.env yaratish va sirlarni generatsiya qilish
	PYTHON=$(PYTHON_BIN) sh deploy/init-env.sh

.PHONY: build
build: deploy/.env ## API image'ini yig'ish
	$(COMPOSE) build

.PHONY: up
up: deploy/.env ## Barcha servislarni ishga tushirish (build bilan)
	$(COMPOSE) up -d --build

.PHONY: down
down: ## Servislarni to'xtatish (ma'lumotlar saqlanadi)
	$(COMPOSE) down

.PHONY: restart
restart: ## api, worker va scheduler'ni qayta ishga tushirish
	$(COMPOSE) restart api worker scheduler

.PHONY: ps
ps: ## Servislar holati
	$(COMPOSE) ps

.PHONY: logs
logs: ## Loglarni kuzatish: make logs s=api (s bo'lmasa, hammasi)
	$(COMPOSE) logs -f --tail=200 $(s)

.PHONY: shell
shell: ## API konteyneriga kirish
	$(COMPOSE) exec api /bin/sh

.PHONY: dbshell
dbshell: ## PostgreSQL konsoli (psql)
	$(COMPOSE) exec postgres sh -c 'psql -U "$$POSTGRES_USER" "$$POSTGRES_DB"'

.PHONY: migrate-prod
migrate-prod: ## Konteyner ichida migratsiyalarni bajarish
	$(COMPOSE) exec api alembic upgrade head

.PHONY: health
health: ## /health endpoint'ini tekshirish (to'g'ridan va domen orqali)
	curl -fsS http://localhost:8000/api/v1/health && echo
	@domain=$$(grep -E '^DOMAIN=' deploy/.env | cut -d= -f2); \
	test -z "$$domain" || { curl -fsS "https://$$domain/api/v1/health" && echo; }

.PHONY: nginx-reload
nginx-reload: ## nginx konfiguratsiyasini tekshirish va qayta yuklash
	$(COMPOSE) exec nginx nginx -t
	$(COMPOSE) exec nginx nginx -s reload

.PHONY: ssl
ssl: ## Sertifikat holati (Let's Encrypt)
	$(COMPOSE) exec certbot certbot certificates

.PHONY: update
update: deploy/.env ## Yangilash: git pull + qayta build + ishga tushirish
	git pull --ff-only
	$(COMPOSE) up -d --build
	$(COMPOSE) ps

.PHONY: backup
backup: ## Metadata bazasi va storage zaxirasi (backups/ papkasiga)
	mkdir -p $(BACKUP_DIR)
	set -o pipefail; $(COMPOSE) exec -T postgres sh -c 'pg_dump -U "$$POSTGRES_USER" "$$POSTGRES_DB"' | gzip > $(BACKUP_DIR)/db_$(STAMP).sql.gz
	$(COMPOSE) exec -T api tar -czf - -C /srv storage > $(BACKUP_DIR)/storage_$(STAMP).tar.gz
	@echo "Zaxira tayyor: $(BACKUP_DIR)/db_$(STAMP).sql.gz, $(BACKUP_DIR)/storage_$(STAMP).tar.gz"

deploy/.env:
	@echo "deploy/.env topilmadi. Avval: make env"; exit 1
