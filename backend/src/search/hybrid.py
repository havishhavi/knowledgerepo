# backend/src/search/hybrid.py
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import numpy as np

from backend.src.search.vector_service import VectorService
from backend.src.database.repository import Repository


@dataclass
class HybridConfig:
    # Fusion weights (semantic vs FTS)
    w_semantic: float = 0.6
    w_fts: float = 0.4


class HybridSearch:
    def __init__(self, repo: Repository, cfg: HybridConfig | None = None):
        self.repo = repo
        self.cfg = cfg or HybridConfig()
        self.vec = VectorService(repo)

    @staticmethod
    def _z(xs: List[float]) -> List[float]:
        """
        Z-score normalize. If len<2 or std==0, return zeros to avoid NaNs.
        """
        if not xs:
            return []
        if len(xs) < 2:
            return [0.0] * len(xs)
        a = np.asarray(xs, dtype=np.float32)
        sd = float(a.std())
        if sd == 0.0:
            return [0.0] * len(xs)
        mu = float(a.mean())
        return list((a - mu) / sd)

    def hybrid_search(
        self,
        query: str,
        filters: Optional[Dict[str, Optional[str]]] = None,
        k: int = 10,
    ) -> List[Dict]:
        """
        Fused search:
          1) FTS over profile_fts (BM25 inverted so higher=better).
          2) Semantic search over embeddings, mapped to profile_id via snippets->profiles.
          3) Z-score normalize each score family, then fuse with configured weights.
          4) Apply (department, role) facet filters; return top-k with details.
        """
        filters = filters or {}

        # --- Run both channels ---
        fts_hits = self.repo.fts_profiles(query, filters)              # [{profile_id, score}]
        sem_hits = self.vec.semantic_top_k(query, k=100)               # [{object_type, object_id, score}]
        prof_sem = self.repo.map_semantic_to_profiles(sem_hits)        # [{profile_id, score}]

        # Align scores by profile id (union of ids across channels)
        ids = []
        seen = set()
        for h in fts_hits:
            pid = int(h["profile_id"])
            if pid not in seen:
                ids.append(pid)
                seen.add(pid)
        for h in prof_sem:
            pid = int(h["profile_id"])
            if pid not in seen:
                ids.append(pid)
                seen.add(pid)

        # Build raw arrays aligned to ids
        fts_by_id = {int(h["profile_id"]): float(h["score"]) for h in fts_hits}
        sem_by_id = {int(h["profile_id"]): float(h["score"]) for h in prof_sem}
        raw_fts = [fts_by_id.get(pid, 0.0) for pid in ids]
        raw_sem = [sem_by_id.get(pid, 0.0) for pid in ids]

        # Z-score each family
        z_fts = self._z(raw_fts)
        z_sem = self._z(raw_sem)

        # Fuse and build results (apply facet filters using authoritative profile rows)
        results: List[Dict] = []
        for idx, pid in enumerate(ids):
            prof = self.repo.get_profile(pid)
            if not prof:
                continue
            # facet filters (authoritative, even if fts already filtered)
            if filters.get("department") and prof.get("department") != filters["department"]:
                continue
            if filters.get("role") and prof.get("role") != filters["role"]:
                continue

            f_score = float(z_fts[idx]) if idx < len(z_fts) else 0.0
            s_score = float(z_sem[idx]) if idx < len(z_sem) else 0.0
            fused = self.cfg.w_semantic * s_score + self.cfg.w_fts * f_score

            results.append(
                {
                    "profile": prof,
                    "score": float(fused),
                    "details": {
                        "z_sem": s_score,
                        "z_fts": f_score,
                        "raw_sem": float(raw_sem[idx]),
                        "raw_fts": float(raw_fts[idx]),
                        "w": {"w_semantic": float(self.cfg.w_semantic), "w_fts": float(self.cfg.w_fts)},
                    },
                }
            )

        # Deterministic tie-breaking: fused desc, then raw_sem desc, raw_fts desc, id asc
        def _key(r: Dict) -> Tuple[float, float, float, int]:
            p = r["profile"]
            pid = int(p["id"])
            d = r["details"]
            return (-r["score"], -d["raw_sem"], -d["raw_fts"], pid)

        results.sort(key=_key)
        return results[:k]
