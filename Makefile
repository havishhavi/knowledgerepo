# Makefile (aligned to knowledgerepo/backend/src/... and ui/Main.py)

# -------- Config --------
API_MODULE := backend.src.api.main:app
API_BASE   := http://localhost:8000
DB_PATH    := data/knowledge_repo.db

export PYTHONPATH := knowledgerepo:.

.PHONY: format lint test migrate scrape reindex run-ui run-api \
        up down logs api-logs ui-logs sh \
        alembic-new alembic-up db-shell

# -------- Quality --------
format:
	black .
	isort .

lint:
	ruff .
	bandit -r backend -r ui

# -------- Tests --------
test:
	pytest -q

# -------- DB / Alembic --------
migrate:
	alembic upgrade head

alembic-new:
	@echo "Usage: make alembic-new m=\"add embeddings\""
	alembic revision -m "$(m)"

alembic-up:
	alembic upgrade head

db-shell:
	@echo "Opening SQLite shell on $(DB_PATH)"
	sqlite3 $(DB_PATH)

# -------- Data Ops --------
# Example: make scrape SEED=https://amzur.com/leadership-team/
scrape:
	python -m backend.src.services.scraping_service --seed "$(SEED)"

# Recompute embeddings via API (ensure server is running)
reindex:
	curl -X POST "$(API_BASE)/admin/reindex"

# -------- Local runs (no Docker) --------
run-api:
	uvicorn $(API_MODULE) --host 0.0.0.0 --port 8000 --reload

run-ui:
	streamlit run ui/Main.py --server.port 8501 --server.address 0.0.0.0

# -------- Docker helpers (compose file at project root) --------
up:
	docker compose up --build -d

down:
	docker compose down

logs:
	docker compose logs -f --tail=200

api-logs:
	docker compose logs -f api

ui-logs:
	docker compose logs -f ui

sh:
	docker compose exec api bash
