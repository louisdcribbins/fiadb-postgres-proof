"""Entry point: python -I run.py <load|reconcile|estimates> data/SQLite_FIADB_MI.db [years...]

Run with -I (isolated mode) so nothing from the working directory or environment is imported; this
file adds only its own folder to the import path.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fiadb_proof import estimates, load, published, reconcile  # noqa: E402

cmd, db, *rest = sys.argv[1:]
out = Path(__file__).resolve().parent / "results"
if cmd == "load":
    load.load(db, out)
elif cmd == "reconcile":
    sys.exit(reconcile.main(db, out))
elif cmd == "estimates":
    rc = estimates.main(db, out, [int(y) for y in rest] or [2022])
    published.main(out)
    sys.exit(rc)
else:
    sys.exit(f"unknown command {cmd}")
