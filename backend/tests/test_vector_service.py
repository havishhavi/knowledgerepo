# backend/tests/test_vector_service.py
import numpy as np
import os
import pytest
from backend.src.database.repository import Repository
from backend.src.search.vector_service import VectorService, DIM, MODEL_NAME

class DummyRepo(Repository):
    def __init__(self): pass  # no file access
    def upsert_embedding(self, *args, **kwargs): self._upsert_called = True
    def is_embedding_current(self, *args, **kwargs): return False
    def list_profiles(self): return [{"id": 1, "name": "Jane", "role": "CTO", "bio": "leads eng"}]
    def list_snippets(self): return [{"id": 11, "profile_id": 1, "title": "bio", "content": "CTO of eng"}]
    def load_all_embeddings(self, model):  # build from what index_all would create
        # two rows, but we won't use this here
        return []

def test_embed_shape_with_mock(monkeypatch):
    # Mock SentenceTransformer.encode to avoid network/model download
    def fake_encode(self, texts, normalize_embeddings=True):
        # Deterministic vectors of size DIM
        base = np.zeros((len(texts), DIM), dtype=np.float32)
        for i, t in enumerate(texts):
            base[i, 0] = float(len(t) % 7)  # simple deterministic seed
            base[i, 1] = 1.0
        # simple L2 norm approx if normalize requested
        if normalize_embeddings:
            n = np.linalg.norm(base, axis=1, keepdims=True) + 1e-8
            base = base / n
        return base

    monkeypatch.setattr("backend.src.search.vector_service.SentenceTransformer.encode", fake_encode)
    repo = DummyRepo()
    vs = VectorService(repo)
    vecs = vs.embed_texts(["hello", "world"])
    assert vecs.shape == (2, DIM)
    # same input twice should be identical
    a = vs.embed_texts(["alpha"])[0]
    b = vs.embed_texts(["alpha"])[0]
    assert np.allclose(a, b, atol=1e-6)

@pytest.mark.skipif(os.getenv("RUN_SLOW_EMBED") != "1", reason="downloads model; set RUN_SLOW_EMBED=1 to run")
def test_real_model_determinism():
    repo = DummyRepo()
    vs = VectorService(repo)
    a = vs.embed_texts(["alpha"])[0]
    b = vs.embed_texts(["alpha"])[0]
    # cosine of identical vectors ~ 1.0
    assert float(np.dot(a, b)) > 0.999
