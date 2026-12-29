"""Load every table of an FIADB SQLite database into PostgreSQL.

Usage: python -m fiadb_proof.load data/SQLite_FIADB_MI.db
Writes results/load_manifest.json (tables, row counts, chosen column types, timings).
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from .common import (PG_SCHEMA, canonical, decide_pg_types, pg_connect, qi, sqlite_columns,
                     sqlite_connect, sqlite_tables)

INDEX_COLUMNS = ("cn", "plt_cn", "stratum_cn", "estn_unit_cn", "eval_cn", "eval_grp_cn", "evalid")


def load(sqlite_path: str, out_dir: Path) -> dict:
    src = sqlite_connect(sqlite_path)
    manifest = {"source": Path(sqlite_path).name, "schema": PG_SCHEMA, "tables": {}}
    with pg_connect() as pg:
        pg.execute(f"DROP SCHEMA IF EXISTS {qi(PG_SCHEMA)} CASCADE")
        pg.execute(f"CREATE SCHEMA {qi(PG_SCHEMA)}")
        pg.commit()
        for table in sqlite_tables(src):
            t0 = time.time()
            cols = sqlite_columns(src, table)
            types = decide_pg_types(src, table, cols)
            target = f"{qi(PG_SCHEMA)}.{qi(table.lower())}"
            coldefs = ", ".join(f"{qi(n.lower())} {t}" for (n, _), t in zip(cols, types))
            pg.execute(f"CREATE TABLE {target} ({coldefs})")
            text_idx = [i for i, t in enumerate(types) if t == "text"]
            n = 0
            select = f"SELECT {', '.join(qi(n_) for n_, _ in cols)} FROM {qi(table)}"
            with pg.cursor() as cur:
                with cur.copy(f"COPY {target} FROM STDIN") as cp:
                    for row in src.execute(select):
                        if text_idx:
                            row = list(row)
                            for i in text_idx:
                                if row[i] is not None:
                                    row[i] = canonical(row[i])
                        cp.write_row(row)
                        n += 1
            lower = [c.lower() for c, _ in cols]
            for ic in INDEX_COLUMNS:
                if ic in lower:
                    pg.execute(f"CREATE INDEX ON {target} ({qi(ic)})")
            pg.commit()
            secs = round(time.time() - t0, 1)
            manifest["tables"][table] = {
                "rows": n,
                "seconds": secs,
                "columns": {c: {"sqlite_declared": d, "postgres": t} for (c, d), t in zip(cols, types)},
            }
            print(f"{table:<40} {n:>12,} rows {secs:>8}s", flush=True)
        pg.execute(f"ANALYZE")
        pg.commit()
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "load_manifest.json").write_text(json.dumps(manifest, indent=1))
    return manifest


if __name__ == "__main__":
    load(sys.argv[1], Path("results"))
