from __future__ import annotations
import os, sqlite3, pathlib

DEFAULT_URL = "sqlite:////app/data/knowledge_repo.db"

def resolve_sqlite_path(url: str | None = None) -> str:
    url = url or os.getenv("DATABASE_URL", DEFAULT_URL)
    if url.startswith("sqlite:////"):
        path = url.replace("sqlite:////", "/", 1)
    elif url.startswith("sqlite:///"):
        path = url.replace("sqlite:///", "", 1)  # relative
    else:
        path = url
    pathlib.Path(path).parent.mkdir(parents=True, exist_ok=True)
    return path

def connect() -> sqlite3.Connection:
    path = resolve_sqlite_path()
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    # sane pragmas for perf and integrity on SQLite
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn
