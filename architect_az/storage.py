"""Single-worker storage adapter; PostgreSQL is opt-in."""
import os
import sqlite3
from contextlib import contextmanager

class Postgres:
    def __init__(self, conn):
        self.conn=conn
    def execute(self, sql, args=()):
        if sql.startswith("INSERT OR REPLACE INTO runs"):
            sql="INSERT INTO runs VALUES (?,?) ON CONFLICT(id) DO UPDATE SET state=EXCLUDED.state"
        return self.conn.execute(sql.replace("?", "%s"),args)

@contextmanager
def connect(path):
    dsn=os.getenv("STUDIO_DATABASE_URL")
    if dsn:
        import psycopg
        from psycopg.rows import dict_row
        with psycopg.connect(dsn,row_factory=dict_row,connect_timeout=5) as conn:
            c=Postgres(conn)
            c.execute("CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, state TEXT NOT NULL)")
            c.execute("CREATE TABLE IF NOT EXISTS memory(id BIGSERIAL PRIMARY KEY, project TEXT, kind TEXT, content TEXT)")
            yield c
    else:
        c=sqlite3.connect(path,timeout=15)
        c.row_factory=sqlite3.Row
        try:
            with c:
                c.execute("CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, state TEXT NOT NULL)")
                c.execute("CREATE TABLE IF NOT EXISTS memory(id INTEGER PRIMARY KEY, project TEXT, kind TEXT, content TEXT)")
                yield c
        finally:
            c.close()
