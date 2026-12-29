# FIADB to PostgreSQL: a migration and reconciliation proof (Michigan)

This repository moves the complete public Forest Inventory and Analysis Database (FIADB) for Michigan
into PostgreSQL and proves two things:

1. **Nothing was lost or changed.** Every table matches the source row for row, checked with
   order-independent row fingerprints, not just row counts.
2. **The science comes out the same.** FIA population estimates (forest land area, timberland area,
   live trees, volume) computed with the documented FIADB estimation method give the same answers in
   PostgreSQL as in the source database, and match the figures FIA published for Michigan.

It was built as a working example for USDA Forest Service RFI 261221 (FIA Integrated Information
Management and Technical Support), which describes selected Oracle-to-PostgreSQL changes as part of
FIA's modernization. It uses only public data.

**What this is not.** The public download is a SQLite database, not FIA's production Oracle database,
so this is not an Oracle-to-PostgreSQL migration. It demonstrates the parts that carry over: moving
FIADB's schema and data into PostgreSQL losslessly, and validating the move against reference results
before anyone relies on it.

## Results

Michigan FIADB, downloaded from the FIA DataMart on 29 December 2026 (`SQLite_FIADB_MI.zip`,
SHA-256 `3a5b37fa24f45cd0f56dd9a6a42a6cc25a042b49ac39f4ffdab6c6a48e6f830a`), loaded into PostgreSQL 17.

**1. Every table matches.** 115 tables, 13,461,009 rows, 0 mismatches
([full table](results/reconciliation.md)). The load took 13.5 minutes and the full reconciliation about 18 minutes on one ordinary computer; 2,942 columns were
typed from the stored data (1,096 double precision, 1,048 bigint, 798 text).

**2. Estimates are identical in both databases** ([full table](results/estimates.md)). Differences are
at the level of floating-point addition order (about 1e-14).

| Estimate (EVALID 262201, Michigan 2022) | SQLite source | PostgreSQL |
|---|---:|---:|
| Forest land area (acres) | 20,035,782 | 20,035,782 |
| Timberland area (acres) | 19,004,047 | 19,004,047 |
| Live trees at least 1 inch diameter, forest land | 14,050,396,933 | 14,050,396,933 |
| Net merchantable volume, live trees at least 5 inches, forest land (cubic feet) | 42,551,118,924 | 42,551,118,924 |
| Sound total-stem bark and wood volume, live trees at least 5 inches, forest land (cubic feet) | 55,475,661,545 | 55,475,661,545 |

The 2025 evaluation (EVALID 262501) was run the same way and also matches.

**3. The PostgreSQL results match FIA's published figures** ([comparison](results/published_comparison.md)):

| Estimate | Published, FS-576 | PostgreSQL | Difference |
|---|---:|---:|---:|
| Forest land area (acres) | 20,035,782 | 20,035,782 | exact |
| Sound total-stem bark and wood volume, ≥5 in., forest land (cubic feet) | 55,475,661,545 | 55,475,661,545 | exact |
| Timberland area (acres) | 19,003,742 | 19,004,047 | +305 (+0.0016%) |

The timberland difference is the same in the source database, so it is not caused by the migration.
FS-576 used data accessed in January 2025 and this download is from December 2026; a condition
reclassified in between, or a detail of FIA's timberland definition not reproduced here, would explain
it. It has not been investigated further.

**Tests:** `tests/test_fingerprint.py` checks that the fingerprint catches changed, dropped and duplicated
rows and ignores row order (`.venv/bin/python -I -m pytest tests`).

## How it works

| Step | Module | What it does |
|---|---|---|
| Load | `fiadb_proof/load.py` | Reads every table's columns, scans the data to see which SQLite storage classes each column actually holds, picks a lossless PostgreSQL type (bigint, double precision, numeric or text), creates the table in schema `fiadb` and bulk-loads it with `COPY`. Adds indexes on key columns (CN, PLT_CN, STRATUM_CN, EVALID and others). Writes `results/load_manifest.json`. |
| Reconcile | `fiadb_proof/reconcile.py` | For every table, converts each value to one canonical text form, hashes each row with SHA-256 and combines the hashes by sum and XOR. Count, sum and XOR must all match, so a changed, missing or duplicated row is caught regardless of row order. Writes `results/reconciliation.md`. |
| Estimates | `fiadb_proof/estimates.py` | Runs the same SQL on both databases: each condition or tree value times its stratum adjustment factor (microplot, subplot or macroplot) times the stratum expansion factor, summed over the strata of one evaluation (EVALID). Writes `results/estimates.md`. |

Why choose types from the data rather than the declared types: SQLite stores each value by storage
class, whatever the column is declared as, so a column declared one way can hold another. Choosing
the PostgreSQL type from what is actually stored means no value is rounded, truncated or rejected.

## Run it yourself

Requirements: Docker, [uv](https://docs.astral.sh/uv/), about 12 GB of free disk.

```sh
# 1. Download Michigan's FIADB (about 1.2 GB zipped, 5.2 GB unzipped) from the FIA DataMart
curl -o data_raw/SQLite_FIADB_MI.zip https://apps.fs.usda.gov/fia/datamart/Databases/SQLite_FIADB_MI.zip
unzip data_raw/SQLite_FIADB_MI.zip -d data

# 2. Start PostgreSQL 17 locally and install dependencies
docker compose up -d
uv sync

# 3. Load, reconcile, estimate
.venv/bin/python -I run.py load data/SQLite_FIADB_MI.db
.venv/bin/python -I run.py reconcile data/SQLite_FIADB_MI.db
.venv/bin/python -I run.py estimates data/SQLite_FIADB_MI.db 2022 2025
```

On Windows use `.venv\Scripts\python.exe`. The database password in `docker-compose.yml` is for a
local, throwaway container only.

FIA updates DataMart regularly; a later download may give slightly different estimates for the same
year if FIA has revised the data. The reconciliation between the two databases does not depend on the
download date.

## Data source and credit

Data: USDA Forest Service, Forest Inventory and Analysis Program, FIADB (public domain), downloaded from
the FIA DataMart. Published reference figures: *Forests of Michigan, 2022*, Resource Update FS-576,
USDA Forest Service, November 2025. Estimation method: *The Forest Inventory and Analysis Database:
Database Description and User Guide* (FIADB User Guide).

This is an independent project, not produced or endorsed by the USDA Forest Service.

Author: Louis D Cribbins. Code is MIT licensed (see `LICENSE`); FIADB data is public domain and not included in this repository.
