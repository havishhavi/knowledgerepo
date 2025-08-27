from backend.src.search.indexing import ensure_fts
import sqlite3
from fastapi import FastAPI
from backend.src.api import routes

app = FastAPI()
app.include_router(routes.router)

@app.on_event("startup")
def startup_event():
    conn = sqlite3.connect("data/knowledge_repo.db")
    ensure_fts(conn)
    conn.close()
