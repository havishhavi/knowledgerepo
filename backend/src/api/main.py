from backend.src.search.indexing import ensure_fts
import sqlite3
from fastapi import FastAPI
from backend.src.api import routes
from backend.src.database.repository import Repository

app = FastAPI()
app.include_router(routes.router)
repo = Repository()


@app.on_event("shutdown")
def _shutdown():
    try:
        repo.conn.close()
    except Exception:
        pass

# @app.on_event("startup")
# def startup_event():
#     conn = sqlite3.connect("data/knowledge_repo.db")
#     ensure_fts(conn)
#     conn.close()
