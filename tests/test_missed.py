"""What the missed mistakes were, and the gap rules that came from them."""
import collections
import csv
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).parent.parent
sys.path[:0] = [str(ROOT / "firmware_check"), str(ROOT / "audit"), str(ROOT)]
from firmware import FW                                                             # noqa: E402

needs_firmware = pytest.mark.skipif(not FW.exists(), reason="firmware not found")


def test_where_the_misses_reach():
    n = collections.Counter((r["set"], r["level"]) for r in csv.DictReader(open(ROOT / "results/missed_reach.csv")))
    assert [n["OpenNerve final", k] for k in "123"] == [26, 16, 17] and [n["OpenNerve new", k] for k in "123"] == [13, 36, 70]


def test_how_big_they_are():
    size = collections.Counter()
    for r in csv.DictReader(open(ROOT / "results/missed_size.csv")):
        small, big = (float(r["strength_mV"]), float(r["impedance_pct"])), [float(r[k]) for k in ("refused", "electrode_rows", "timing_us", "may_start", "limit_mA")]
        size["big" if any(big) or small[0] > 2 or small[1] > 3 else "small" if any(small) else "none"] += 1
    assert size == {"none": 12, "small": 8, "big": 19}


@needs_firmware
def test_gap_rules_on_the_original_firmware():
    import gap_rules
    broken = {rule.__name__ for rule in gap_rules.RULES if list(rule())}
    assert broken == {"one_sided_ramp", "low_and_high_resistors"}      # predictions 12 and 5


@needs_firmware
def test_unpaired_pulse_without_ramps():
    from train_balance import nets, trains
    q, P = trains(0, 0, 10, 10, 5)
    for k in range(4):
        t = q[k * P + (k > 0):(k + 1) * P + 1]
        assert ((t > 0.01).sum(), (t < -0.01).sum()) == (49, 50)
    assert max(map(abs, nets(*trains(2, 2, 10, 90, 5)))) < 0.01
