"""The reconciliation must catch any changed, dropped or duplicated row, and ignore row order."""
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fiadb_proof.common import Fingerprint, canonical  # noqa: E402

ROWS = [("247049862010854", 1, 0.25, "MACR", None), ("247049863010854", 2, 0.75, "SUBP", 12.5)]


def fp(rows):
    f = Fingerprint()
    for r in rows:
        f.add(r)
    return f.as_tuple()


def test_order_does_not_matter():
    assert fp(ROWS) == fp(list(reversed(ROWS)))


def test_changed_value_is_caught():
    changed = [ROWS[0], ("247049863010854", 2, 0.7500001, "SUBP", 12.5)]
    assert fp(ROWS) != fp(changed)


def test_dropped_and_duplicated_rows_are_caught():
    assert fp(ROWS) != fp(ROWS[:1])
    assert fp(ROWS) != fp(ROWS + ROWS[:1])


def test_null_differs_from_empty_string():
    assert canonical(None) != canonical("")


def test_same_number_same_form_across_drivers():
    # SQLite may return 5 (int) where PostgreSQL returns 5.0 (double) or Decimal('5')
    assert canonical(5) == canonical(5.0) == canonical(Decimal("5"))
    assert canonical(0.1) == canonical(Decimal("0.1"))
