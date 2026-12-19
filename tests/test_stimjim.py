"""Stimjim (Open Ephys), blind test: rules frozen from its README in commit 89cf33b before its code was read.
Its unmodified firmware runs on a simulated RP2354B board (other_devices/stimjim)."""
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "other_devices" / "stimjim"))
import check_rules as r                                                     # noqa: E402
from stimjim import FW, segments, run                                        # noqa: E402

pytestmark = pytest.mark.skipif(not FW.exists(), reason="Stimjim firmware not found")


def test_boots_with_the_readmes_calibration():
    out, *_ = run([])
    assert "current offsets: 11, 8" in out and "Ready to go!" in out


def test_two_stage_pulses_are_exact():
    _, rows, _, _ = run([(0, "serial", "S0,1,3,2000,6000; 1000,0,100; -1000,0,100"), (500, "serial", "T0")])
    on = [s for s in segments(rows, 0, 400, 7000) if s[2] == 1]
    assert [round(s[1], 2) for s in on] == [100.0] * 6 and len({round(s[0] - on[0][0]) % 2000 for s in on[::2]}) == 1


@pytest.mark.parametrize("rule", [r.r1, r.r2, r.r3, r.r4, r.r5, r.r6, r.r7, r.r9, r.r10, r.r12, r.r13, r.r14])
def test_rules_that_hold(rule):
    assert rule() == []


def test_mode_3_does_not_ground_a_channel_set_by_hand():
    """README: mode 3 = no output. A channel left at a manual voltage keeps it during the train."""
    assert len(r.r8()) == 2


def test_readme_falling_edge_trigger_makes_the_pin_an_output():
    """README: R1,2,1 = falling-edge trigger. The firmware makes IN1 a sync output instead."""
    found = r.r11()
    assert len(found) == 1 and "Programming IN1 as output" in found[0]
