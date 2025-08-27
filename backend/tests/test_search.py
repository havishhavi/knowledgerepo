import sqlite3
import pytest
from backend.src.search.indexing import ensure_fts, fts_search

def seed_profiles(conn):
    conn.execute("CREATE VIRTUAL TABLE IF NOT EXISTS profile_fts USING fts5(profile_id UNINDEXED, name, role, bio)")
    conn.execute("CREATE TRIGGER IF NOT EXISTS profiles_ai AFTER INSERT ON profiles BEGIN INSERT INTO profile_fts(rowid, profile_id, name, role, bio) VALUES (new.id, new.id, new.name, new.role, new.bio); END;")
    conn.execute("CREATE TRIGGER IF NOT EXISTS profiles_ad AFTER DELETE ON profiles BEGIN DELETE FROM profile_fts WHERE rowid = old.id; END;")
    conn.execute("CREATE TRIGGER IF NOT EXISTS profiles_au AFTER UPDATE ON profiles BEGIN UPDATE profile_fts SET name = new.name, role = new.role, bio = new.bio WHERE rowid = new.id; END;")
    conn.execute("INSERT INTO profiles (id, name, role, bio) VALUES (1, 'Alice Smith', 'CEO', 'Chief executive officer of the company.')")
    conn.execute("INSERT INTO profiles (id, name, role, bio) VALUES (2, 'Bob Jones', 'Marketing Lead', 'Heads the marketing department.')")
    conn.execute("INSERT INTO profiles (id, name, role, bio) VALUES (3, 'Carol Lee', 'Engineer', 'Software engineer in R&D.')")
    conn.commit()

@pytest.fixture
def db():
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE profiles (id INTEGER PRIMARY KEY, name TEXT, role TEXT, bio TEXT)")
    seed_profiles(conn)
    yield conn
    conn.close()

def test_fts_search_ceo(db):
    results = fts_search(db, "ceo")
    assert results and results[0]["profile_id"] == 1

def test_fts_search_marketing(db):
    results = fts_search(db, "marketing")
    assert results and results[0]["profile_id"] == 2

def test_fts_search_empty(db):
    results = fts_search(db, "")
    assert results == []
