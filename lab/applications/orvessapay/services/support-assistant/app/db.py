import os
from pathlib import Path

from psycopg_pool import ConnectionPool

MIGRATIONS = Path(__file__).resolve().parent.parent / "migrations"


def connect(url):
    pool = ConnectionPool(url, min_size=1, max_size=10, open=True, kwargs={"autocommit": True})
    pool.wait(timeout=30)
    return pool


def migrate(pool):
    with pool.connection() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())")
        conn.execute("SELECT pg_advisory_lock(42)")
        try:
            applied = {row[0] for row in conn.execute("SELECT version FROM schema_migrations")}
            for path in sorted(MIGRATIONS.glob("*.sql")):
                if path.stem in applied:
                    continue
                with conn.transaction():
                    conn.execute(path.read_text())
                    conn.execute("INSERT INTO schema_migrations (version) VALUES (%s)", (path.stem,))
        finally:
            conn.execute("SELECT pg_advisory_unlock(42)")


def database_url():
    return os.environ["DATABASE_URL"]
