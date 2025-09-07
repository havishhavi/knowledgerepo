# alembic revision -m "add embeddings table + FTS5 and triggers"
#alembic upgrade head
from alembic import op
import sqlalchemy as sa

revision = "002_add_embeddings_and_fts"
down_revision = "001_init"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    insp = sa.inspect(bind)

    # 1) embeddings table (idempotent behavior via inspector checks)
    existing_tables = insp.get_table_names()
    if "embeddings" not in existing_tables:
        op.create_table(
            "embeddings",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("object_type", sa.String, nullable=False),   # 'profile' | 'snippet'
            sa.Column("object_id", sa.Integer, nullable=False),
            sa.Column("model", sa.String, nullable=False),         # e.g. all-MiniLM-L6-v2
            sa.Column("dim", sa.Integer, nullable=False),          # e.g. 384
            sa.Column("vector", sa.LargeBinary, nullable=False),   # raw float32 bytes
            sa.Column("content_hash", sa.Text, nullable=True),
            sa.Column("created_at", sa.DateTime, server_default=sa.func.now(), index=True),
        )

    # unique composite index for upsert logic
    idx_names = {i["name"] for i in insp.get_indexes("embeddings")} if "embeddings" in existing_tables else set()
    if "ux_embeddings_obj_model" not in idx_names:
        op.create_index(
            "ux_embeddings_obj_model",
            "embeddings",
            ["object_type", "object_id", "model"],
            unique=True,
        )
    if "ix_embeddings_model" not in idx_names:
        op.create_index("ix_embeddings_model", "embeddings", ["model"], unique=False)

    # 2) Optional: add columns to snippets so semantic search can use title/url/tags
    if "snippets" in existing_tables:
        snip_cols = {c["name"] for c in insp.get_columns("snippets")}
        with op.batch_alter_table("snippets") as batch:
            if "title" not in snip_cols:
                batch.add_column(sa.Column("title", sa.String(), nullable=True))
            if "url" not in snip_cols:
                batch.add_column(sa.Column("url", sa.String(), nullable=True))
            if "tags" not in snip_cols:
                batch.add_column(sa.Column("tags", sa.String(), nullable=True))

    # 3) FTS5 virtual table + triggers for profiles (SQLite)
    #    Safe to run even if already present.
    op.execute("""
    CREATE VIRTUAL TABLE IF NOT EXISTS profile_fts USING fts5(
        name, role, bio,
        content='profiles', content_rowid='id'
    );
    """)

    # Triggers to keep FTS in sync with profiles
    op.execute("""
    CREATE TRIGGER IF NOT EXISTS profiles_ai AFTER INSERT ON profiles BEGIN
      INSERT INTO profile_fts(rowid, name, role, bio) VALUES (new.id, new.name, new.role, new.bio);
    END;
    """)
    op.execute("""
    CREATE TRIGGER IF NOT EXISTS profiles_au AFTER UPDATE ON profiles BEGIN
      INSERT INTO profile_fts(profile_fts, rowid, name, role, bio)
        VALUES('delete', old.id, old.name, old.role, old.bio);
      INSERT INTO profile_fts(rowid, name, role, bio)
        VALUES (new.id, new.name, new.role, new.bio);
    END;
    """)
    op.execute("""
    CREATE TRIGGER IF NOT EXISTS profiles_ad AFTER DELETE ON profiles BEGIN
      INSERT INTO profile_fts(profile_fts, rowid, name, role, bio)
        VALUES('delete', old.id, old.name, old.role, old.bio);
    END;
    """)


def downgrade():
    # Drop FTS triggers and table
    op.execute("DROP TRIGGER IF EXISTS profiles_ai;")
    op.execute("DROP TRIGGER IF EXISTS profiles_au;")
    op.execute("DROP TRIGGER IF EXISTS profiles_ad;")
    op.execute("DROP TABLE IF EXISTS profile_fts;")

    # Remove optional snippet columns (if present)
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "snippets" in insp.get_table_names():
        snip_cols = {c["name"] for c in insp.get_columns("snippets")}
        with op.batch_alter_table("snippets") as batch:
            if "tags" in snip_cols:
                batch.drop_column("tags")
            if "url" in snip_cols:
                batch.drop_column("url")
            if "title" in snip_cols:
                batch.drop_column("title")

    # Drop embeddings indexes then table
    existing = set(insp.get_table_names())
    if "embeddings" in existing:
        idx_names = {i["name"] for i in insp.get_indexes("embeddings")}
        if "ix_embeddings_model" in idx_names:
            op.drop_index("ix_embeddings_model", table_name="embeddings")
        if "ux_embeddings_obj_model" in idx_names:
            op.drop_index("ux_embeddings_obj_model", table_name="embeddings")
        op.drop_table("embeddings")
