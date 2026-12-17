"""Lidhja me SQL Server dhe funksione ndihmëse për pyetje (queries)."""
from contextlib import contextmanager
from decimal import Decimal
from datetime import date, datetime

import pyodbc

from . import config


def connection_string(database: str | None = None) -> str:
    parts = [
        f"DRIVER={{{config.DB_DRIVER}}}",
        f"SERVER={config.DB_SERVER}",
        f"DATABASE={database or config.DB_NAME}",
        "TrustServerCertificate=yes",
    ]
    if config.DB_USER:
        parts += [f"UID={config.DB_USER}", f"PWD={config.DB_PASSWORD}"]
    else:
        parts.append("Trusted_Connection=yes")
    return ";".join(parts)


@contextmanager
def connect(autocommit: bool = False):
    conn = pyodbc.connect(connection_string(), autocommit=autocommit)
    try:
        yield conn
        if not autocommit:
            conn.commit()
    except Exception:
        if not autocommit:
            conn.rollback()
        raise
    finally:
        conn.close()


def _clean(value):
    """Kthen vlerat e SQL Server në tipe që JSON i kupton."""
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


def _rows(cursor) -> list[dict]:
    columns = [c[0] for c in cursor.description]
    return [{col: _clean(val) for col, val in zip(columns, row)} for row in cursor.fetchall()]


def query(sql: str, *params) -> list[dict]:
    with connect() as conn:
        cur = conn.cursor()
        cur.execute(sql, params)
        return _rows(cur)


def query_one(sql: str, *params) -> dict | None:
    rows = query(sql, *params)
    return rows[0] if rows else None


def execute(sql: str, *params) -> int:
    with connect() as conn:
        cur = conn.cursor()
        cur.execute(sql, params)
        return cur.rowcount


def insert(sql: str, *params) -> int:
    """Ekzekuton një INSERT dhe kthen id-në e re (SCOPE_IDENTITY funksionon edhe me trigger-a)."""
    with connect() as conn:
        cur = conn.cursor()
        cur.execute(f"SET NOCOUNT ON; {sql}; SELECT CAST(SCOPE_IDENTITY() AS INT);", params)
        while cur.description is None and cur.nextset():
            pass
        return cur.fetchone()[0]
