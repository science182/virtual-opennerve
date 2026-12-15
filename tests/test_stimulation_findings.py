"""Pins down what the firmware does today. If the firmware is fixed, these are expected to fail."""
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "firmware_check"))
import firmware                                                                     # noqa: E402
import study                                                                        # noqa: E402

pytestmark = pytest.mark.skipif(not firmware.FW.exists(), reason="firmware source not found")
BUS_A, BUS_B = {"CH1", "CH2", "ENCL"}, {"CH3", "CH4"}


def same_bus(a, c):
    return {a, c} <= BUS_A or {a, c} <= BUS_B


def test_second_phase_exists_only_within_one_bus():
    for a, c, kind in study.electrode_pairs():
        assert kind == ("no current path" if a == c else "two phases" if same_bus(a, c) else "one phase"), (a, c)


def test_impedance_is_wrong_across_buses():
    for a, c, rises, zero, starts_after_short in study.impedance():
        if same_bus(a, c):
            assert rises == zero == pytest.approx(1000, rel=0.01) and not starts_after_short
        else:
            assert rises > 2500 and zero == pytest.approx(500, rel=0.01) and starts_after_short


def test_overlapping_ramps_drop_suddenly():
    falls = {(u, d): v for u, d, v in study.ramps()}
    assert falls[10, 5] == 1.0                                  # ramp-down skipped completely
    assert all(v < 0.2 for (u, d), v in falls.items() if u + d <= 10)


def test_log_timestamp_writes_past_its_buffer():
    assert "stack-buffer-overflow" in study.log_overflow()


def test_high_impedance_is_never_reported():
    """A broken lead reads far above any load, but the test compares the current with itself."""
    for limit in (0.5, 1.0, 3.0, 5.0):
        for ohm in (1000, 10_000, 1e9):
            s = firmware.Stimulator(SP13=limit)
            s.therapy_starts_after_impedance_test(ohm)
            assert s.facts()["highs_logged"] == 0 and s.get("SP13") == limit


def test_dead_short_leaves_an_invalid_limit_that_caps_nothing():
    s = firmware.Stimulator(SP02=5.0, SP13=0.5)
    s.run(4)
    assert s.get("SP02") == 0.5                                     # normally capped

    s = firmware.Stimulator(SP02=5.0, SP13=0.5)
    assert not s.therapy_starts_after_impedance_test(0)             # blocked while the short is in the log
    s.therapy_starts_after_impedance_test(1000)
    limit = s.get("SP13")
    assert limit != limit                                           # still not a number after a good reading

    s = firmware.Stimulator(SP02=5.0, SP13=limit)                   # the same settings with an empty log
    assert s.run(4) is not None and s.get("SP02") == 5.0            # starts, uncapped
