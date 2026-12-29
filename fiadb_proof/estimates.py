"""Population estimates computed from the POP_* tables, run identically on SQLite and PostgreSQL.

The SQL follows the FIADB User Guide's documented estimation method: each condition's or tree's
unadjusted value is multiplied by the stratum adjustment factor for its plot design component
(microplot, subplot or macroplot) and by the stratum expansion factor, then summed over the strata
of one evaluation (EVALID). The same SQL text runs on both databases.

Usage: python -m fiadb_proof.estimates data/SQLite_FIADB_MI.db
Writes results/estimates.csv and results/estimates.md.
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

from .common import PG_SCHEMA, pg_connect, sqlite_connect

AREA_ADJ = "CASE c.prop_basis WHEN 'MACR' THEN s.adj_factor_macr ELSE s.adj_factor_subp END"
TREE_ADJ = """CASE WHEN t.dia IS NULL THEN s.adj_factor_subp
                   WHEN t.dia < 5.0 THEN s.adj_factor_micr
                   WHEN t.dia < COALESCE(p.macro_breakpoint_dia, 9999) THEN s.adj_factor_subp
                   ELSE s.adj_factor_macr END"""

AREA_FROM = """FROM pop_stratum s
  JOIN pop_plot_stratum_assgn a ON a.stratum_cn = s.cn
  JOIN cond c ON c.plt_cn = a.plt_cn
  WHERE s.evalid = {evalid}"""

TREE_FROM = """FROM pop_stratum s
  JOIN pop_plot_stratum_assgn a ON a.stratum_cn = s.cn
  JOIN plot p ON p.cn = a.plt_cn
  JOIN cond c ON c.plt_cn = a.plt_cn
  JOIN tree t ON t.plt_cn = c.plt_cn AND t.condid = c.condid
  WHERE s.evalid = {evalid}"""

# (key, label, unit, evaluation type, SQL)
ESTIMATES = [
    ("forest_area", "Forest land area", "acres", "EXPCURR",
     f"SELECT SUM(c.condprop_unadj * {AREA_ADJ} * s.expns) {AREA_FROM} AND c.cond_status_cd = 1"),
    ("timberland_area", "Timberland area", "acres", "EXPCURR",
     f"SELECT SUM(c.condprop_unadj * {AREA_ADJ} * s.expns) {AREA_FROM} AND c.cond_status_cd = 1 "
     "AND c.reservcd = 0 AND c.siteclcd IN (1, 2, 3, 4, 5, 6)"),
    ("live_trees", "Live trees at least 1 inch diameter, forest land", "trees", "EXPVOL",
     f"SELECT SUM(t.tpa_unadj * {TREE_ADJ} * s.expns) {TREE_FROM} "
     "AND c.cond_status_cd = 1 AND t.statuscd = 1"),
    ("net_volume", "Net merchantable volume, live trees at least 5 inches, forest land", "cubic feet", "EXPVOL",
     f"SELECT SUM(t.volcfnet * t.tpa_unadj * {TREE_ADJ} * s.expns) {TREE_FROM} "
     "AND c.cond_status_cd = 1 AND t.statuscd = 1 AND t.dia >= 5.0"),
    ("sound_total_stem_volume", "Sound total-stem bark and wood volume, live trees at least 5 inches, forest land",
     "cubic feet", "EXPVOL",
     f"SELECT SUM((t.voltssnd + COALESCE(t.voltssnd_bark, 0)) * t.tpa_unadj * {TREE_ADJ} * s.expns) {TREE_FROM} "
     "AND c.cond_status_cd = 1 AND t.statuscd = 1 AND t.dia >= 5.0"),
]

EVALS_SQL = """SELECT e.evalid, e.end_invyr, t.eval_typ
FROM pop_eval e JOIN pop_eval_typ t ON t.eval_cn = e.cn
WHERE t.eval_typ IN ('EXPCURR', 'EXPVOL')
ORDER BY e.end_invyr DESC, e.evalid DESC"""


def evaluations(con) -> dict[str, dict[int, int]]:
    """end inventory year -> EVALID, per evaluation type."""
    out: dict[str, dict[int, int]] = {"EXPCURR": {}, "EXPVOL": {}}
    for evalid, year, typ in con.execute(EVALS_SQL).fetchall():
        out[typ].setdefault(int(year), int(evalid))
    return out


def run_all(con, years: list[int]) -> list[tuple]:
    evs = evaluations(con)
    rows = []
    for year in years:
        for key, label, unit, typ, sql in ESTIMATES:
            evalid = evs[typ].get(year)
            if evalid is None:
                continue
            (value,) = con.execute(sql.format(evalid=evalid)).fetchone()
            rows.append((year, evalid, key, label, unit, float(value)))
    return rows


def main(sqlite_path: str, out_dir: Path, years: list[int]) -> int:
    src = sqlite_connect(sqlite_path)
    a = run_all(src, years)
    with pg_connect() as pg:
        pg.execute(f"SET search_path TO {PG_SCHEMA}")
        b = run_all(pg, years)
    assert [r[:5] for r in a] == [r[:5] for r in b], "evaluation lists differ between databases"
    out = []
    for ra, rb in zip(a, b):
        diff = rb[5] - ra[5]
        rel = abs(diff) / abs(ra[5]) if ra[5] else 0.0
        out.append((*ra[:5], ra[5], rb[5], diff, rel))
        print(f"{ra[0]} {ra[1]} {ra[2]:<16} sqlite={ra[5]:,.0f} postgres={rb[5]:,.0f} rel_diff={rel:.2e}")
    out_dir.mkdir(parents=True, exist_ok=True)
    with open(out_dir / "estimates.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["end_invyr", "evalid", "key", "estimate", "unit", "sqlite", "postgres", "difference",
                    "relative_difference"])
        w.writerows(out)
    lines = ["# Population estimates: SQLite source vs PostgreSQL", "",
             "| Inventory year | EVALID | Estimate | SQLite | PostgreSQL | Relative difference |",
             "|---|---|---|---:|---:|---:|"]
    lines += [f"| {r[0]} | {r[1]} | {r[3]} ({r[4]}) | {r[5]:,.0f} | {r[6]:,.0f} | {r[8]:.1e} |" for r in out]
    (out_dir / "estimates.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    worst = max(r[8] for r in out)
    return 0 if worst < 1e-9 else 1


if __name__ == "__main__":
    yrs = [int(y) for y in sys.argv[2:]] or [2022]
    sys.exit(main(sys.argv[1], Path("results"), yrs))
