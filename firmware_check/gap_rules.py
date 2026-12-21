"""Six rules for the gaps that audit/missed_size.py showed. Written 2026-12-21 AFTER seeing which planted mistakes were missed.

So catching those mistakes proves nothing, and no published score uses these rules. They are for finding out whether the real
firmware breaks one. Written and committed before they were run on it. Two different electrodes throughout.
Run: OPENNERVE_FW=<folder> python firmware_check/gap_rules.py     prints one line per rule
"""
import math
import pathlib
import sys

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
from firmware import Stimulator                                                     # noqa: E402
from rules import PAIRS, dac_mv                                                     # noqa: E402
from vnerve.parameters import VALUES                                                # noqa: E402


def first_pulse():
    """The very first pulse after a start already runs anode to cathode, so the reversed second pulse has a partner."""
    for a, c in PAIRS:
        r = Stimulator(SP10=a, SP09=c, SP05=0, SP06=0).run(2)
        want = np.zeros(5)
        want[a - 1], want[c - 1] = 1, -1
        if r is None or not np.array_equal(r[0, 0, 1:6], want):
            yield f"{a}/{c}: {None if r is None else r[0, 0, 1:6]}"


def late_setup():
    """Electrodes connect for the next pulse in the last 1 ms before it, or at the pulse's end if later. 1 ms is our choice."""
    for hz in (1, 2, 4, 5, 7, 10, 30, 100, 400, 1000, 2000):
        for width in (50, 500, 1000):
            s = Stimulator(SP04=hz, SP03=width, SP05=0, SP06=0)
            if s.run(2) is None:
                yield f"{hz} Hz {width} us refused"
                continue
            period, end, setup = s.timer()
            if not max(end, period - 1000) <= setup <= period:
                yield f"{hz} Hz {width} us: set up at {setup:.0f} of {period:.0f}, pulse ends {end:.0f}"


def one_sided_ramp():
    """With a ramp on one side only, that side follows its ramp, the other side goes straight to full or zero, and rest is zero."""
    for up, down, on, off, hz in ((0, 5, 10, 10, 5), (5, 0, 10, 10, 5), (0, 10, 10, 10, 20), (9, 0, 10, 10, 50), (0, 2, 20, 0, 10), (3, 0, 10, 0, 10)):
        full, dt = dac_mv(0.2), 0.5 / hz
        r = Stimulator(SP05=up, SP06=down, SP07=on, SP08=off, SP04=hz).run(int(2 * hz * (on + off) * 2.5))
        if r is None:
            yield f"{up}/{down} refused"
            continue
        n = np.arange(len(r))
        t = n * dt % (on + off)                                       # strength while pulse n is on
        model = np.where(t < up, np.sin(math.pi / 2 * t / max(up, 1e-9)), np.where(t <= on - down, 1.0, np.where(t < on, np.sin(math.pi / 2 * np.clip(on - t, 0, None) / max(down, 1e-9)), 0)))
        slack = full * math.pi / 2 * dt / max(up, down) * 1.05 + 2
        wrong = np.flatnonzero((abs(r[:, 0, 6] - full * model) > slack) & (t < on - 1e-9))
        if len(wrong):
            k = wrong[0]
            yield f"up {up} down {down} on {on} off {off} {hz} Hz: {len(wrong)} of {len(r)} pulses off; first, pulse {k} at {t[k]:.2f} s is {r[k, 0, 6]:.0f} mV, expected {full * model[k]:.0f}"


def many_trains():
    """The ramp stays in step with the train: the tenth train looks like the second."""
    for up, down, on, off, hz in ((2, 2, 10, 10, 5), (3, 5, 10, 10, 50), (2, 1, 10, 10, 7), (4, 4, 20, 10, 30)):
        n = 2 * hz * (on + off)
        r = Stimulator(SP05=up, SP06=down, SP07=on, SP08=off, SP04=hz).run(10 * n)
        if r is None:
            yield f"{hz} Hz refused"
            continue
        far = abs(r[9 * n:10 * n, 0, 6] - r[n:2 * n, 0, 6]).max()
        step = dac_mv(0.2) * math.pi / 2 * (0.5 / hz) / min(up, down) * 1.05 + 2
        if far > step:
            yield f"up {up} down {down} on {on} off {off} {hz} Hz: tenth train differs by {far:.0f} mV (one step is {step:.0f})"


def test_changes_only_the_limit():
    """A scheduled impedance test with a healthy load changes no setting except the maximum safe strength, and never raises that."""
    for ohm in (800, 1500, 3000):
        s = Stimulator()
        before = {k: s.get(k) for k in VALUES}
        s.therapy_starts_after_impedance_test(ohm)
        for k, v in before.items():
            now = s.get(k)
            if (k != "SP13" and now != v) or (k == "SP13" and not now <= v + 1e-9):
                yield f"{ohm} ohm: {k} {v} -> {now}"


def low_and_high_resistors():
    """300 and 3000 ohm read within 3%, like the 500 and 2000 ohm that rules.py checks."""
    for a, c in PAIRS:
        for ohm in (300, 3000):
            got = Stimulator(SP10=a, SP09=c).impedance(ohm)
            if not abs(got - ohm) <= 0.03 * ohm:
                yield f"{a}/{c}: {ohm} ohm reads {got:.0f}"


RULES = [first_pulse, late_setup, one_sided_ramp, many_trains, test_changes_only_the_limit, low_and_high_resistors]

if __name__ == "__main__":
    for rule in RULES:
        bad = list(rule())
        print(f"{rule.__name__}: " + ("holds" if not bad else f"BROKEN {len(bad)}: " + " | ".join(bad[:4])))
