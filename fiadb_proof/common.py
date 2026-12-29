"""Shared helpers: connections, type decisions and the canonical value form used for reconciliation."""
from __future__ import annotations

import hashlib
import os
import sqlite3
from decimal import Decimal

import psycopg

PG_DSN = os.environ.get("PG_DSN", "postgresql://fiadb:fiadb-local-only@localhost:55432/fiadb")
PG_SCHEMA = os.environ.get("PG_SCHEMA", "fiadb")
MAX_EXACT_INT = 2**53  # largest integer a double holds exactly


def sqlite_connect(path: str) -> sqlite3.Connection:
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    con.text_factory = str
    return con


def pg_connect() -> psycopg.Connection:
    return psycopg.connect(PG_DSN, autocommit=False)


def qi(name: str) -> str:
    """Quote an identifier the same way for SQLite and PostgreSQL."""
    return '"' + name.replace('"', '""') + '"'


def sqlite_tables(con: sqlite3.Connection) -> list[str]:
    rows = con.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
    ).fetchall()
    return [r[0] for r in rows]


def sqlite_columns(con: sqlite3.Connection, table: str) -> list[tuple[str, str]]:
    return [(r[1], (r[2] or "").upper()) for r in con.execute(f"PRAGMA table_info({qi(table)})")]


def decl_affinity_type(decl: str) -> str:
    """PostgreSQL type for a column with no stored values, following SQLite's affinity rules."""
    if "INT" in decl:
        return "bigint"
    if any(k in decl for k in ("CHAR", "CLOB", "TEXT")) or decl == "" or "BLOB" in decl:
        return "text"
    if any(k in decl for k in ("REAL", "FLOA", "DOUB")):
        return "double precision"
    return "double precision"


def decide_pg_types(con: sqlite3.Connection, table: str, cols: list[tuple[str, str]]) -> list[str]:
    """Pick a lossless PostgreSQL type per column from the storage classes actually present.

    SQLite stores values by storage class, not by declared type, so one scan of the table records
    which classes occur in each column:
      only integers           -> bigint
      reals (with or without integers, all integers exactly representable) -> double precision
      integers beyond 2^53 mixed with reals -> numeric
      any text or blob        -> text
    """
    parts = []
    for name, _ in cols:
        c = qi(name)
        parts += [
            f"SUM(typeof({c})='integer')",
            f"SUM(typeof({c})='real')",
            f"SUM(typeof({c}) IN ('text','blob'))",
            f"MAX(CASE WHEN typeof({c})='integer' THEN abs({c}) END)",
        ]
    row = con.execute(f"SELECT {', '.join(parts)} FROM {qi(table)}").fetchone()
    types = []
    for i, (_, decl) in enumerate(cols):
        n_int, n_real, n_text, max_int = (row[4 * i + k] for k in range(4))
        n_int, n_real, n_text = n_int or 0, n_real or 0, n_text or 0
        if n_text:
            types.append("text")
        elif n_real and n_int and (max_int or 0) >= MAX_EXACT_INT:
            types.append("numeric")
        elif n_real:
            types.append("double precision")
        elif n_int:
            types.append("bigint")
        else:
            types.append(decl_affinity_type(decl))
    return types


def canonical(v) -> str:
    """One text form per value, identical for SQLite and PostgreSQL reads of the same datum."""
    if v is None:
        return "\\N"
    if isinstance(v, bool):
        return str(int(v))
    if isinstance(v, int):
        return str(v)
    if isinstance(v, Decimal):
        return str(int(v)) if v == v.to_integral_value() else repr(float(v))
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() and abs(v) < MAX_EXACT_INT else repr(v)
    if isinstance(v, (bytes, memoryview)):
        return bytes(v).hex()
    return str(v)


class Fingerprint:
    """Order-independent fingerprint of a set of rows: count, sum and XOR of 64-bit row hashes."""

    def __init__(self) -> None:
        self.rows = 0
        self.sum = 0
        self.xor = 0

    def add(self, row) -> None:
        h = hashlib.sha256("\x1f".join(canonical(v) for v in row).encode("utf-8")).digest()
        x = int.from_bytes(h[:8], "big")
        self.rows += 1
        self.sum = (self.sum + x) % 2**64
        self.xor ^= x

    def as_tuple(self) -> tuple[int, str, str]:
        return self.rows, f"{self.sum:016x}", f"{self.xor:016x}"
