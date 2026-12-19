"""The same method on two other open-source stimulators (Rice University). Their code is run unmodified."""
import pathlib
import sys

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "other_devices"))
from devices import MINI, RODENT, ministimo, rodent, rodent_phases                   # noqa: E402
import pytest                                                                        # noqa: E402

pytestmark = pytest.mark.skipif(not (MINI.exists() and RODENT.exists()), reason="Rice firmware not found")

DEFAULT = [(20000, 1, 7500, 100, 60, 0)]


def test_ministimo_pulses_are_balanced_and_as_set():
    rows, _, shown = ministimo(1, [(1e5, "current", 50)])
    assert shown["current"] == 50
    on = rows[rows[:, 3] > 0]
    assert set(on[:, 3]) == {50} and {(1, 0), (0, 1)} <= {tuple(r) for r in on[:, 1:3]}


def test_ministimo_restart_loses_the_current_setting():
    """Saved in byte 5 (main.c:69), read back from byte 4 (main.c:321)."""
    _, flash, before = ministimo(1, [(1e5, "id", 7), (2e5, "current", 50)])
    rows, _, after = ministimo(1, flash=flash)
    assert before["current"] == 50 and before["id"] == 7
    assert after["current"] == 0 and after["id"] == 50 and rows[:, 3].max() == 0


def test_rodent_normal_pulses():
    p = rodent_phases(rodent(0.2, DEFAULT))
    assert set(p[:, 1]) == {60} and abs(p[:, 2].sum()) <= 1


def test_rodent_change_during_a_pulse_leaves_it_on():
    t0 = rodent_phases(rodent(0.2, DEFAULT))[3 * 2, 0]
    stuck = rodent_phases(rodent((t0 + 8e4) / 1e6, DEFAULT + [(t0 - 800, 1, 7500, 90, 60, 0)]))
    calm = rodent_phases(rodent((t0 + 8e4) / 1e6, DEFAULT + [(t0 - 3000, 1, 7500, 90, 60, 0)]))
    assert stuck[:, 1].max() > 10000 and calm[:, 1].max() == 60


def test_ministimo_fix_keeps_settings_after_restart():
    from device_fixes import fixed
    folder = fixed("ministimo_flash")
    _, flash, _ = ministimo(1, [(1e5, "id", 7), (2e5, "current", 50)], folder=folder)
    rows, _, after = ministimo(1, flash=flash, folder=folder)
    assert after["current"] == 50 and after["id"] == 7 and rows[:, 3].max() == 50


def test_rodent_fix_closes_the_window():
    from device_fixes import fixed
    folder = fixed("rodent_restart")
    t0 = rodent_phases(rodent(0.2, DEFAULT))[3 * 2, 0]
    for dt in range(-900, -700, 5):                  # the original's 120 us window is inside this range
        p = rodent_phases(rodent((t0 + 8e4) / 1e6, DEFAULT + [(t0 + dt, 1, 7500, 90, 60, 0)], folder=folder))
        assert p[:, 1].max() == 60
