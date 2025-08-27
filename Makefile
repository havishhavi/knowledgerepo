# Makefile
.PHONY: format lint test migrate scrape reindex run-ui run-api

format:
	black .
	isort .

lint:
	ruff .
	bandit -r app

test:
	pytest tests

migrate:
	alembic upgrade head

scrape:
	python -m app.services.scraper_cli

reindex:
	python -m app.services.reindex

run-ui:
	streamlit run ui/Main.py --server.port 8501

run-api:
	uvicorn app.api.main:app --host 0.0.0.0 --port 8000
