# backend/tests/test_hybrid.py
from backend.src.search.hybrid import HybridSearch, HybridConfig
import numpy as np

class FakeRepo:
    def get_profile(self, pid):
        profiles = {
            1: {"id": 1, "name": "Alice", "role": "CTO", "department": "Engineering", "bio": "", "photo": None, "source": None, "created_at": None},
            2: {"id": 2, "name": "Bob",   "role": "Head of Marketing", "department": "Marketing", "bio": "", "photo": None, "source": None, "created_at": None},
            3: {"id": 3, "name": "Cara",  "role": "VP Sales", "department": "Sales", "bio": "", "photo": None, "source": None, "created_at": None},
        }
        return profiles.get(pid)

    def fts_profiles(self, query, filters=None):
        # Higher is better; numbers chosen to test z-score fusion
        return [{"profile_id": 1, "score": 0.2}, {"profile_id": 2, "score": 0.5}, {"profile_id": 3, "score": 0.1}]

    def map_semantic_to_profiles(self, sem_hits):
        # Pretend semantic prefers (1 > 3 > 2)
        return [{"profile_id": 1, "score": 0.9}, {"profile_id": 3, "score": 0.6}, {"profile_id": 2, "score": 0.2}]

class FakeVS:
    def semantic_top_k(self, query, k=100):
        # Not used directly; HybridSearch calls repo.map_semantic_to_profiles on this output
        return [{"object_type": "profile", "object_id": 1, "score": 0.9},
                {"object_type": "profile", "object_id": 3, "score": 0.6},
                {"object_type": "profile", "object_id": 2, "score": 0.2}]

def test_hybrid_fusion_and_ranking(monkeypatch):
    repo = FakeRepo()
    # Patch VectorService inside hybrid to avoid model use
    monkeypatch.setattr("backend.src.search.hybrid.VectorService", lambda r: FakeVS())
    hs = HybridSearch(repo, cfg=HybridConfig(w_semantic=0.6, w_fts=0.4))
    out = hs.hybrid_search("cto", {}, k=3)
    # The fused order should favor profile 1, then 2/3 depending on z-scores
    assert len(out) == 3
    assert out[0]["profile"]["id"] == 1

def test_hybrid_filters(monkeypatch):
    repo = FakeRepo()
    monkeypatch.setattr("backend.src.search.hybrid.VectorService", lambda r: FakeVS())
    hs = HybridSearch(repo, cfg=HybridConfig())
    out = hs.hybrid_search("lead", {"department": "Marketing"}, k=5)
    # Only Bob (id=2) from Marketing should remain
    assert len(out) >= 1
    assert all(r["profile"]["department"] == "Marketing" for r in out)
