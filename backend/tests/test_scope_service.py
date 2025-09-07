# backend/tests/test_scope_service.py
from backend.src.services.scope_service import classify
from types import SimpleNamespace

class FakeRepo:
    def list_profiles(self):
        return [
            {"id": 1, "name": "Alice Smith", "role": "CTO", "department": "Engineering"},
            {"id": 2, "name": "Bob Lee", "role": "Head of Marketing", "department": "Marketing"},
        ]

def test_scope_positive():
    repo = FakeRepo()
    out = classify("who leads marketing", repo)
    assert out["in_scope"] is True
    assert out["suggestions"] == []

def test_scope_negative():
    repo = FakeRepo()
    out = classify("weather in tampa today", repo)
    assert out["in_scope"] is False
    assert len(out["suggestions"]) >= 2
