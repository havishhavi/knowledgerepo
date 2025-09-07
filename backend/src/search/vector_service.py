from typing import Literal, List, Dict
import hashlib
import numpy as np
from sentence_transformers import SentenceTransformer
from backend.src.database.repository import Repository

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
DIM = 384

class VectorService:
    def __init__(self, repo: Repository, model_name: str = MODEL_NAME):
        self.repo = repo
        self.model_name = model_name
        self.model = SentenceTransformer(model_name)

    def embed_texts(self, texts: List[str]) -> np.ndarray:
        vec = self.model.encode(texts, normalize_embeddings=True)
        return vec.astype(np.float32)

    def _hash(self, text: str) -> str:
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    def upsert_embedding(
        self,
        object_type: Literal["profile", "snippet"],
        object_id: int,
        text: str,
        model: str = MODEL_NAME,
        dim: int = DIM,
    ) -> None:
        vec = self.embed_texts([text])[0]
        self.repo.upsert_embedding(object_type, object_id, model, dim, vec.tobytes(), self._hash(text))

    def index_all(self) -> Dict[str, int]:
        updated = 0
        # Profiles
        for p in self.repo.list_profiles():
            text = " ".join([p.get("name") or "", p.get("role") or "", p.get("bio") or ""]).strip()
            if not text:
                continue
            if self.repo.is_embedding_current("profile", p["id"], self.model_name, self._hash(text)):
                continue
            self.upsert_embedding("profile", p["id"], text)
            updated += 1

        # Snippets
        for s in self.repo.list_snippets():
            text = " ".join([s.get("title") or "", s.get("content") or ""]).strip()[:5000]
            if not text:
                continue
            if self.repo.is_embedding_current("snippet", s["id"], self.model_name, self._hash(text)):
                continue
            self.upsert_embedding("snippet", s["id"], text)
            updated += 1

        return {"updated": updated}

    def semantic_top_k(self, query: str, k: int = 20):
        embs = self.repo.load_all_embeddings(self.model_name)
        if not embs:
            return []
        mat = np.vstack([np.frombuffer(e.vector, dtype=np.float32) for e in embs])
        q = self.embed_texts([query])[0]
        scores = (mat @ q)  # cosine if normalized
        top = np.argsort(-scores)[:k]
        out = []
        for i in top:
            e = embs[i]
            out.append({"object_type": e.object_type, "object_id": e.object_id, "score": float(scores[i])})
        return out
