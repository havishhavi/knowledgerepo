# backend/src/database/repository.py
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Dict, List
import sqlite3
import contextlib

from backend.src.database.utils import connect


# ---- Data rows ----
@dataclass
class EmbRow:
    object_type: str      # 'profile' | 'snippet'
    object_id: int
    model: str
    dim: int
    vector: bytes         # raw float32 bytes
    content_hash: str | None


# ---- Repository ----
class Repository:
    def __init__(self, db_path: str | None = None):
        # env-driven; db_path is ignored intentionally
        self.conn = connect()
        self._column_cache: Dict[str, set[str]] = {}

    # Context manager sugar
    def __enter__(self) -> "Repository":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def close(self) -> None:
        with contextlib.suppress(Exception):
            self.conn.close()

    # ---- Introspection helpers ----
    def _cols(self, table: str) -> set[str]:
        if table not in self._column_cache:
            try:
                cur = self.conn.execute(f"PRAGMA table_info({table});")
                rows = cur.fetchall()
            except Exception:
                rows = []
            self._column_cache[table] = {row["name"] for row in rows} if rows else set()
        return self._column_cache[table]

    def _has(self, table: str, col: str) -> bool:
        return col in self._cols(table)

    # ============================================================
    # Embeddings (requires migration 002 to create the table + UNIQUE index)
    # ============================================================
    def upsert_embedding(
        self,
        object_type: str,
        object_id: int,
        model: str,
        dim: int,
        vector_bytes: bytes,
        content_hash: str,
    ) -> None:
        """
        Requires a UNIQUE constraint or index on (object_type, object_id, model).
        If you see 'ON CONFLICT clause does not match...' at runtime, ensure your 002 migration
        creates a UNIQUE index, e.g.:
            CREATE UNIQUE INDEX IF NOT EXISTS ux_embeddings_obj_model
            ON embeddings(object_type, object_id, model);
        """
        self.conn.execute(
            """
            INSERT INTO embeddings(object_type, object_id, model, dim, vector, content_hash, created_at)
            VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(object_type, object_id, model) DO UPDATE SET
              dim=excluded.dim,
              vector=excluded.vector,
              content_hash=excluded.content_hash
            ;
            """,
            (object_type, object_id, model, dim, vector_bytes, content_hash),
        )
        self.conn.commit()

    def is_embedding_current(self, object_type: str, object_id: int, model: str, content_hash: str) -> bool:
        try:
            cur = self.conn.execute(
                "SELECT content_hash FROM embeddings WHERE object_type=? AND object_id=? AND model=?",
                (object_type, object_id, model),
            )
        except sqlite3.OperationalError as e:
            # If the table doesn't exist yet, it's not current
            if "no such table: embeddings" in str(e).lower():
                return False
            raise
        row = cur.fetchone()
        return bool(row and row[0] == content_hash)

    def load_all_embeddings(self, model: str) -> List[EmbRow]:
        try:
            cur = self.conn.execute(
                "SELECT object_type, object_id, model, dim, vector, content_hash FROM embeddings WHERE model=?",
                (model,),
            )
        except sqlite3.OperationalError as e:
            if "no such table: embeddings" in str(e).lower():
                # treat as empty index until migration runs
                return []
            raise
        return [EmbRow(*tuple(r)) for r in cur.fetchall()]

    # ============================================================
    # Domain loaders (profiles, snippets)
    # Matches your 001_init.py; tolerates extra columns added later
    # ============================================================
    def list_profiles(self) -> List[dict]:
        # Select only columns that exist
        cols = ["id", "name", "role", "department", "bio", "contact", "photo", "source", "created_at"]
        existing = [c for c in cols if self._has("profiles", c)]
        if not existing:
            return []
        cur = self.conn.execute(f"SELECT {', '.join(existing)} FROM profiles")
        return [dict(r) for r in cur.fetchall()]

    def list_snippets(self) -> List[dict]:
        # Base schema has: id, profile_id, content, created_at
        base_cols = [c for c in ["id", "profile_id", "content", "created_at"] if self._has("snippets", c)]
        if not base_cols:
            return []
        # Optional columns if you add them later
        opt_cols = [c for c in ["title", "url", "tags"] if self._has("snippets", c)]
        cols = base_cols + opt_cols
        cur = self.conn.execute(f"SELECT {', '.join(cols)} FROM snippets")
        return [dict(r) for r in cur.fetchall()]

    def get_profile(self, pid: int) -> Optional[dict]:
        cols = ["id", "name", "role", "department", "bio", "contact", "photo", "source", "created_at"]
        existing = [c for c in cols if self._has("profiles", c)]
        if not existing:
            return None
        placeholders = ", ".join(existing)
        cur = self.conn.execute(f"SELECT {placeholders} FROM profiles WHERE id=?", (pid,))
        row = cur.fetchone()
        return dict(row) if row else None

    # ============================================================
    # Hybrid search helpers
    # ============================================================
    def map_semantic_to_profiles(self, sem_hits: List[dict]) -> List[dict]:
        """
        sem_hits: [{object_type: 'profile'|'snippet', object_id: int, score: float}]
        Returns:   [{profile_id: int, score: float}] max score per profile
        """
        by_profile: Dict[int, float] = {}

        for h in sem_hits:
            if h.get("object_type") == "profile":
                pid = int(h["object_id"])
            else:
                # lookup owning profile for the snippet
                cur = self.conn.execute(
                    "SELECT profile_id FROM snippets WHERE id=?",
                    (int(h["object_id"]),),
                )
                row = cur.fetchone()
                if not row:
                    continue
                pid = int(row[0])

            score = float(h["score"])
            prev = by_profile.get(pid)
            if prev is None or score > prev:
                by_profile[pid] = score

        return [{"profile_id": pid, "score": sc} for pid, sc in by_profile.items()]

    def fts_profiles(self, query: str, filters: Optional[dict] = None) -> List[dict]:
        """
        Requires `profile_fts` virtual table with content=profiles and rowid=id.
        Returns list of {profile_id, score} where higher is better.
        """
        filters = filters or {}
        # Ensure table exists; if not, return empty
        try:
            self.conn.execute("SELECT count(*) FROM profile_fts LIMIT 1")
        except sqlite3.OperationalError:
            return []

        cur = self.conn.execute(
            """
            SELECT p.id as profile_id, bm25(profile_fts) as score
            FROM profile_fts f
            JOIN profiles p ON p.id = f.rowid
            WHERE profile_fts MATCH ?
            """,
            (query,),
        )
        rows = cur.fetchall()
        # bm25: lower is better; invert so higher is better
        hits = [{"profile_id": int(r["profile_id"]), "score": -float(r["score"])} for r in rows]

        # Apply facet filters in Python (simple and safe)
        out: List[dict] = []
        for h in hits:
            prof = self.get_profile(h["profile_id"]) or {}
            if filters.get("department") and prof.get("department") != filters["department"]:
                continue
            if filters.get("role") and prof.get("role") != filters["role"]:
                continue
            out.append(h)
        return out
