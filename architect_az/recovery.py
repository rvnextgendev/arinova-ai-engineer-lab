import os
from contextlib import contextmanager
@contextmanager
def lock(run_id):
    dsn=os.getenv("STUDIO_DATABASE_URL")
    if not dsn:
        yield
        return
    import psycopg
    with psycopg.connect(dsn,autocommit=True,connect_timeout=5) as conn:
        conn.execute("SELECT pg_advisory_lock(hashtextextended(%s,0))",(run_id,))
        try: yield
        finally: conn.execute("SELECT pg_advisory_unlock(hashtextextended(%s,0))",(run_id,))
