# migrations/env.py
import os
from alembic import context
from sqlalchemy import engine_from_config, pool, text

# Allow override via env (defaults to your first migration)
STAMP_REV = os.getenv("STAMP_REV", "001_init")

# Alembic Config object, provides access to the .ini values.
config = context.config

# Inject DATABASE_URL from env if present
db_url = os.getenv("DATABASE_URL")
if db_url:
    config.set_main_option("sqlalchemy.url", db_url)

# If you use ORM metadata autogenerate, set it here; we keep None for simple SQL migrations
target_metadata = None


def _bootstrap_stamp_if_needed(connection) -> None:
    """
    If 'alembic_version' is missing/empty but base tables already exist,
    write a row to 'alembic_version' so 'upgrade head' won't try to recreate them.
    This prevents 'table ... already exists' errors on partially-initialized DBs.
    """
    try:
        # Check if alembic_version exists and has a row
        need_stamp = False
        try:
            row = connection.exec_driver_sql("SELECT COUNT(*) FROM alembic_version").fetchone()
            need_stamp = (row is None) or (row[0] == 0)
        except Exception:
            # version table missing -> need to stamp
            need_stamp = True

        # Consider "profiles" as presence of base schema (from 001_init)
        base_present = False
        try:
            # If the table exists, this SELECT will succeed (even if empty)
            connection.exec_driver_sql("SELECT 1 FROM profiles LIMIT 1")
            base_present = True
        except Exception:
            base_present = False

        if need_stamp and base_present:
            connection.exec_driver_sql(
                "CREATE TABLE IF NOT EXISTS alembic_version (version_num VARCHAR(32) NOT NULL)"
            )
            connection.exec_driver_sql("DELETE FROM alembic_version")
            connection.execute(
                text("INSERT INTO alembic_version (version_num) VALUES (:v)"),
                {"v": STAMP_REV},
            )
            # no explicit commit; Alembic wraps this in a transaction
    except Exception:
        # Be conservative: never block migrations if stamping check fails
        pass


def run_migrations_offline():
    """Run migrations in 'offline' mode."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    """Run migrations in 'online' mode."""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        # SQLite niceties
        if connection.dialect.name == "sqlite":
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")

        # Auto-stamp if needed before running the migration scripts
        _bootstrap_stamp_if_needed(connection)

        context.configure(connection=connection, target_metadata=target_metadata)

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
