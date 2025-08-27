import sqlite3

def ensure_fts(conn: sqlite3.Connection):
    conn.execute('''
    CREATE VIRTUAL TABLE IF NOT EXISTS profile_fts USING fts5(
        profile_id UNINDEXED,
        name,
        role,
        bio,
        content='profiles',
        content_rowid='id'
    );
    ''')
    conn.executescript('''
    CREATE TRIGGER IF NOT EXISTS profiles_ai AFTER INSERT ON profiles BEGIN
        INSERT INTO profile_fts(rowid, profile_id, name, role, bio)
        VALUES (new.id, new.id, new.name, new.role, new.bio);
    END;
    CREATE TRIGGER IF NOT EXISTS profiles_ad AFTER DELETE ON profiles BEGIN
        DELETE FROM profile_fts WHERE rowid = old.id;
    END;
    CREATE TRIGGER IF NOT EXISTS profiles_au AFTER UPDATE ON profiles BEGIN
        UPDATE profile_fts SET
            name = new.name,
            role = new.role,
            bio = new.bio
        WHERE rowid = new.id;
    END;
    ''')

def fts_search(conn: sqlite3.Connection, query: str, limit: int = 20):
    query = (query or '').strip()
    if not query:
        return []
    sql = '''
    SELECT profile_id, bm25(profile_fts) AS rank,
           snippet(profile_fts, 2, '<b>', '</b>', '...', 10) AS snippet
    FROM profile_fts
    WHERE profile_fts MATCH ?
    ORDER BY rank ASC
    LIMIT ?
    '''
    cur = conn.execute(sql, (query, limit))
    return [
        {"profile_id": row[0], "rank": row[1], "snippet": row[2]}
        for row in cur.fetchall()
    ]
