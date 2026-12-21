"""Pulse Pal 3 (Sanworks), blind test: rules frozen from USING.md and PROTOCOL.md in commit 1675839 before the
firmware was read. Its unmodified firmware v22 runs on a simulated Teensy 4.1 board (other_devices/pulsepal)."""
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "other_devices" / "pulsepal"))
import pulsepal                                                             # noqa: E402

pytestmark = pytest.mark.skipif(not (pulsepal.FW / "PulsePal.ino").exists(), reason="Pulse Pal firmware not found")

if (pulsepal.FW / "PulsePal.ino").exists():
    import pulsepal_rules as r                                              # noqa: E402
    import pulsepal_rules2                                                  # noqa: E402
    RULES = r.RULES + pulsepal_rules2.RULES
else:
    RULES = []


def test_default_pulses():
    run = r.Run([(5000, "serial", r.op(77, b"\x01"))], 10_000)
    p = run.pulses(1)
    assert [x[2] for x in p[:3]] == [49152] * 3 and all(abs(x[1] - 10) <= 0.1 for x in p[:3])
    assert abs((p[1][0] - p[0][0]) - 110) <= 0.1


def test_trigger_latency_matches_the_bench_measurement():
    lat = []
    for k in range(10):
        t = 5000 + k
        run = r.Run([(0, "serial", r.train(ph1=10, ipi=10, train=40, v1=50000, link1=1)), (t, "edge", 1, "rise"), (t + 100, "edge", 1, "fall")], 20_000)
        lat.append(run.pulses(1)[0][0] * 10 - t)
    assert 17 <= min(lat) and max(lat) <= 28                                # Sanworks measured 18-28 us


@pytest.mark.parametrize("rule", RULES, ids=lambda f: f.__name__)
def test_rule_holds(rule):
    assert rule() == []
