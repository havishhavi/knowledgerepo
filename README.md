# Smart Knowledge Repository

A production-ready, N-layer Python 3.11 system for knowledge extraction, search, and scope-aware chat, featuring:
- UI: Streamlit (Chat, Browse, Admin tabs)
- API: FastAPI
- Services: Scraping, Indexing, Search, Chat
- Data: SQLite (profiles, snippets, embeddings, FTS5, triggers)
- Utilities, Schemas, Mediation (LLM adapters)
- Hybrid search (keyword FTS + semantic)
- Scope-aware RAG chat with citations
- Config via env, Docker, Makefile, pre-commit
- Analytics, export/import/backup, scheduled recrawls

## Quick Start

1. `docker-compose up --build`
2. Access UI at `http://localhost:8501`
3. See `docs/` for API, architecture, and DEMO_SAMPLES

## Features
- Profile scraping with BFS, multi-template parsing, deduplication
- Hybrid search (FTS5 + all-MiniLM-L6-v2 embeddings)
- Facet filters, query understanding, synonym expansion
- Scope-aware chat with citations and domain enforcement
- Admin: scrape, reindex, analytics, export/import
- Scheduled recrawls (APScheduler)
- Pre-commit: black, isort, ruff, bandit
- Tests for all major modules

## Directory Structure
- `app/` — All source code (api, services, data, utils, schemas, adapters)
- `ui/` — Streamlit UI
- `migrations/` — DB migrations
- `tests/` — Unit/integration tests
- `docs/` — Documentation, DEMO_SAMPLES
- `docker/`, `Makefile`, `.env.example`, `docker-compose.yml`

## Requirements
- Python 3.11
- Docker, docker-compose

## License
MIT

## Keyword Search API

- `GET /profiles?query=...&page=...&page_size=...` — Full-text search using SQLite FTS5. Returns ranked results with snippets. If no query, returns latest profiles.
- `GET /profiles/{id}` — Returns full profile and related snippets.

### Example

```
GET /profiles?query=ceo

Response:
{
  "results": [
    {"profile_id": 1, "rank": 0.0, "snippet": "...<b>ceo</b>..."}, ...
  ],
  "total": 1
}

GET /profiles/1

Response:
{
  "id": 1,
  "name": "Alice Smith",
  ...,
  "snippets": [ {"id": 1, "content": "..."}, ... ]
}
```

See `backend/src/search/indexing.py` for FTS logic and `backend/tests/test_search.py` for tests.

## How to Ingest Profiles

To scrape and ingest profiles from a website:

```
python -m backend.src.services.scraping_service --seed https://amzur.com/leadership-team/
```

- Discovers profile pages via sitemap, link patterns, and BFS crawl.
- Extracts structured fields (name, role, department, bio, contact, photo).
- Deduplicates by (name, role, source).
- Writes profiles and related snippets to SQLite and refreshes FTS.
- Logs how many profiles/snippets were added or skipped.

See `backend/tests/test_scraping_service.py` for extraction and deduplication tests.



# how many rows?
docker compose exec api python -c "import sqlite3; con=sqlite3.connect('/app/data/knowledge_repo.db'); print('profiles:', con.execute('select count(*) from profiles').fetchone()[0])"

# peek a few rows (id, name, role, source)
docker compose exec api python -c "import sqlite3; con=sqlite3.connect('/app/data/knowledge_repo.db'); print(con.execute('select id,name,role,source from profiles order by id desc limit 10').fetchall())"

# try FTS search (if /profiles?query=... is wired)
curl \"http://localhost:8000/profiles?query=Surya\"





///from here 
docker compose down --volumes --remove-orphans
docker compose up --build