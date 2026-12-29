"""Reconcile every table between the SQLite source and the PostgreSQL copy.

For each table: row count, and an order-independent fingerprint of every row (each value converted to
one canonical text form, the row hashed with SHA-256, hashes summed and XORed). A table matches only
if count, sum and XOR all agree, so any changed, dropped or duplicated row shows up.

Usage: python -m fiadb_proof.reconcile data/SQLite_FIADB_MI.db
Writes results/reconciliation.csv and results/reconciliation.md.
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

from .common import PG_SCHEMA, Fingerprint, pg_connect, qi, sqlite_columns, sqlite_connect, sqlite_tables


def fingerprint_sqlite(con, table, cols) -> Fingerprint:
    fp = Fingerprint()
    for row in con.execute(f"SELECT {', '.join(qi(c) for c, _ in cols)} FROM {qi(table)}"):
        fp.add(row)
    return fp


def fingerprint_pg(pg, table, cols) -> Fingerprint:
    fp = Fingerprint()
    sql = f"SELECT {', '.join(qi(c.lower()) for c, _ in cols)} FROM {qi(PG_SCHEMA)}.{qi(table.lower())}"
    with pg.cursor(name=f"fp_{table.lower()}") as cur:
        cur.itersize = 20000
        cur.execute(sql)
        for row in cur:
            fp.add(row)
    return fp


def main(sqlite_path: str, out_dir: Path) -> int:
    src = sqlite_connect(sqlite_path)
    results = []
    with pg_connect() as pg:
        for table in sqlite_tables(src):
            cols = sqlite_columns(src, table)
            a = fingerprint_sqlite(src, table, cols).as_tuple()
            b = fingerprint_pg(pg, table, cols).as_tuple()
            ok = a == b
            results.append((table, len(cols), a[0], b[0], a[1], b[1], a[2], b[2], "MATCH" if ok else "MISMATCH"))
            print(f"{table:<40} {a[0]:>12,} {b[0]:>12,} {'MATCH' if ok else 'MISMATCH'}", flush=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    with open(out_dir / "reconciliation.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["table", "columns", "sqlite_rows", "postgres_rows", "sqlite_sum", "postgres_sum",
                    "sqlite_xor", "postgres_xor", "result"])
        w.writerows(results)
    bad = [r for r in results if r[-1] != "MATCH"]
    total_rows = sum(r[2] for r in results)
    lines = ["# Table reconciliation: SQLite source vs PostgreSQL", "",
             f"Tables: {len(results)} · rows: {total_rows:,} · mismatches: {len(bad)}", "",
             "| Table | Columns | SQLite rows | PostgreSQL rows | Fingerprint |", "|---|---:|---:|---:|---|"]
    lines += [f"| {r[0]} | {r[1]} | {r[2]:,} | {r[3]:,} | {r[8]} |" for r in results]
    (out_dir / "reconciliation.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], Path("results")))
