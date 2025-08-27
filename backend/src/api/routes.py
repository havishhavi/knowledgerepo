from fastapi import APIRouter, Query, HTTPException
from backend.src.search.indexing import fts_search
import sqlite3

router = APIRouter()

def get_db():
    return sqlite3.connect("data/knowledge_repo.db")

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
