"""Compare PostgreSQL estimates with the figures FIA published for Michigan, 2022.

Source: Forests of Michigan, 2022. Resource Update FS-576, USDA Forest Service, November 2025
(data accessed from FIADB on 29 January 2025).
Writes results/published_comparison.md from results/estimates.csv.
"""
from __future__ import annotations

import csv
from pathlib import Path

PUBLISHED_2022 = {
    "forest_area": 20_035_782,
    "timberland_area": 19_003_742,
    "sound_total_stem_volume": 55_475_661_545,
}


def main(out_dir: Path) -> None:
    rows = list(csv.DictReader(open(out_dir / "estimates.csv", newline="")))
    lines = ["# PostgreSQL estimates vs published FIA figures (Michigan, 2022)", "",
             "Published: *Forests of Michigan, 2022*, Resource Update FS-576 (November 2025).", "",
             "| Estimate | Published (FS-576) | PostgreSQL | Difference |", "|---|---:|---:|---:|"]
    for r in rows:
        if r["end_invyr"] != "2022" or r["key"] not in PUBLISHED_2022:
            continue
        pub = PUBLISHED_2022[r["key"]]
        mine = round(float(r["postgres"]))
        d = mine - pub
        lines.append(f"| {r['estimate']} ({r['unit']}) | {pub:,} | {mine:,} | "
                     f"{'exact' if d == 0 else f'{d:+,} ({d / pub:+.4%})'} |")
    (out_dir / "published_comparison.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
