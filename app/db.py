from __future__ import annotations

import os
import re
import sqlite3
from typing import Iterable, Optional

try:
    import psycopg
    from psycopg.rows import dict_row
except ImportError:  # Optional dependency for Postgres
    psycopg = None
    dict_row = None


_INSERT_IGNORE_RE = re.compile(r"INSERT\s+OR\s+IGNORE", re.IGNORECASE)


def _adapt_sql(sql: str, dialect: str) -> str:
    if dialect != "postgres":
        return sql

    adapted = sql.replace("?", "%s")
    if _INSERT_IGNORE_RE.search(adapted):
        adapted = _INSERT_IGNORE_RE.sub("INSERT", adapted)
        adapted = adapted.rstrip().rstrip(";")
        adapted = f"{adapted} ON CONFLICT DO NOTHING"
    return adapted


class Database:
    def __init__(self, dialect: str, conn):
        self.dialect = dialect
        self.conn = conn

    def execute(self, sql: str, params: Optional[tuple] = None):
        adapted = _adapt_sql(sql, self.dialect)
        return self.conn.execute(adapted, params or ())

    def executemany(self, sql: str, rows: Iterable[tuple]):
        adapted = _adapt_sql(sql, self.dialect)
        return self.conn.executemany(adapted, rows)

    def insert_returning_id(self, sql: str, params: tuple) -> Optional[int]:
        adapted = _adapt_sql(sql, self.dialect).rstrip().rstrip(";")
        if self.dialect == "postgres":
            cursor = self.conn.execute(f"{adapted} RETURNING id", params)
            row = cursor.fetchone()
            return row["id"] if row else None
        cursor = self.conn.execute(adapted, params)
        return cursor.lastrowid

    def commit(self) -> None:
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    def __getattr__(self, item):
        return getattr(self.conn, item)


def connect(db_path: str, database_url: Optional[str] = None) -> Database:
    if database_url:
        if psycopg is None:
            raise RuntimeError("psycopg is required for DATABASE_URL connections")
        conn = psycopg.connect(database_url, row_factory=dict_row)
        return Database("postgres", conn)

    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return Database("sqlite", conn)


def init_db(conn: Database, schema_path: str) -> None:
    with open(schema_path, "r", encoding="utf-8") as handle:
        schema_sql = handle.read()
    if conn.dialect == "postgres":
        statements = [stmt.strip() for stmt in schema_sql.split(";") if stmt.strip()]
        for statement in statements:
            conn.execute(statement)
    else:
        conn.executescript(schema_sql)
    conn.commit()


def ensure_schema(conn: Database) -> None:
    if conn.dialect != "sqlite":
        return
    table = conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'grids'"
    ).fetchone()
    if not table:
        return

    cols = {row["name"] for row in conn.execute("PRAGMA table_info(grids)").fetchall()}
    if "parent_id" not in cols:
        conn.execute("ALTER TABLE grids ADD COLUMN parent_id INTEGER")
    if "depth" not in cols:
        conn.execute("ALTER TABLE grids ADD COLUMN depth INTEGER NOT NULL DEFAULT 0")
    conn.commit()


def execute_many(conn: Database, sql: str, rows: Iterable[tuple]) -> None:
    conn.executemany(sql, rows)
    conn.commit()
