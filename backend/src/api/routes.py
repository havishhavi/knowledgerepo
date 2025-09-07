from fastapi import APIRouter, Query, HTTPException
from backend.src.search.indexing import fts_search
from backend.src.search.vector_service import VectorService
from backend.src.search.hybrid import HybridSearch
from backend.src.services.scope_service import classify
from backend.src.database.utils import connect
from backend.src.database.repository import Repository  
import sqlite3


router = APIRouter()

# def get_db():
#     return sqlite3.connect("data/knowledge_repo.db")
def get_db():
    return connect()

@router.get("/profiles")
def search_profiles(
    query: str = Query(None, min_length=0, max_length=100),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100)
):
    conn = get_db()
    if query and query.strip():
        results = fts_search(conn, query.strip(), limit=page_size)
        return {"results": results, "total": len(results)}
    offset = (page - 1) * page_size
    cur = conn.execute(
        "SELECT id, name, role, bio, created_at FROM profiles ORDER BY created_at DESC LIMIT ? OFFSET ?",
        (page_size, offset)
    )
    profiles = [
        dict(zip(["id", "name", "role", "bio", "created_at"], row))
        for row in cur.fetchall()
    ]
    return {"results": profiles, "total": len(profiles)}

@router.get("/profiles/{profile_id}")
def get_profile(profile_id: int):
    conn = get_db()
    cur = conn.execute("SELECT id, name, role, bio, department, contact, photo, source, created_at FROM profiles WHERE id = ?", (profile_id,))
    row = cur.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Profile not found")
    profile = dict(zip(["id", "name", "role", "bio", "department", "contact", "photo", "source", "created_at"], row))
    snippets = conn.execute("SELECT id, content FROM snippets WHERE profile_id = ?", (profile_id,)).fetchall()
    profile["snippets"] = [{"id": s[0], "content": s[1]} for s in snippets]
    return profile

@router.post("/admin/reindex")
def reindex_embeddings():
    """
    Re-embed all profiles/snippets and upsert into the `embeddings` table.
    """
    # If you have Repository(db_path=...) available:
    repo = Repository(db_path="data/knowledge_repo.db")
    vs = VectorService(repo)
    return vs.index_all()

@router.get("/search")
def hybrid_search(
    query: str = Query(..., min_length=1, max_length=200),
    department: str | None = Query(None),
    role: str | None = Query(None),
    k: int = Query(10, ge=1, le=50),
):
    repo = Repository(db_path="data/knowledge_repo.db")

    # 1) Scope check
    scope = classify(query, repo)
    if not scope["in_scope"]:
        # (Optional) log zero-hit query to a simple table for analytics later
        try:
            repo.conn.execute(
                "CREATE TABLE IF NOT EXISTS query_logs (q TEXT, in_scope INT, created_at TEXT DEFAULT CURRENT_TIMESTAMP)"
            )
            repo.conn.execute("INSERT INTO query_logs(q, in_scope) VALUES (?, ?)", (query, 0))
            repo.conn.commit()
        except Exception:
            pass

        return {
            "results": [],
            "in_scope": False,
            "reason": scope["reason"],
            "suggestions": scope["suggestions"],
        }

    # 2) Proceed with hybrid search if in-scope
    hs = HybridSearch(repo)
    results = hs.hybrid_search(query, {"department": department, "role": role}, k)

    serialized = []
    for r in results:
        p = r["profile"]
        serialized.append({
            "profile": {
                "id": int(p["id"]),
                "name": p.get("name"),
                "role": p.get("role"),
                "department": p.get("department"),
                "bio": p.get("bio"),
                "photo": p.get("photo"),
                "source": p.get("source"),
                "created_at": p.get("created_at"),
            },
            "score": float(r["score"]),
            "details": {
                "z_sem": float(r["details"]["z_sem"]),
                "z_fts": float(r["details"]["z_fts"]),
                "w": r["details"]["w"],
            }
        })

    # (Optional) log successful in-scope query
    try:
        repo.conn.execute(
            "CREATE TABLE IF NOT EXISTS query_logs (q TEXT, in_scope INT, created_at TEXT DEFAULT CURRENT_TIMESTAMP)"
        )
        repo.conn.execute("INSERT INTO query_logs(q, in_scope) VALUES (?, ?)", (query, 1))
        repo.conn.commit()
    except Exception:
        pass

    return {
        "results": serialized,
        "in_scope": True,
        "suggestions": [],  # none needed when in-scope
    }


@router.get("/scope")
def scope_check(query: str = Query(..., min_length=1, max_length=200)):
    repo = Repository(db_path="data/knowledge_repo.db")
    return classify(query, repo)
