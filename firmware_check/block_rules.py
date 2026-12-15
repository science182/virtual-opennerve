"""Rules for nerve-block mode: pulses on CH1/CH2 and a sine wave on CH3/CH4. Run: python firmware_check/block_rules.py

Kept apart from rules.py so that the planted-mistake scores, which used rules.py, can still be repeated.
OpenNerve's public documents set no limit for imbalance. The 1% below is our choice.
"""
import json
import math
import pathlib
import sys

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
from firmware import NerveBlock                                                      # noqa: E402
from rules import dac_mv                                                             # noqa: E402


def sine(r):
    """Signed strength on CH3 (mV): positive when CH3 is the source."""
    return (1.0 * (r["ch3"] == 2) - (r["ch4"] == 2)) * r["dac2"]


def charge(r, start, end):
    """Charge each way between two times (s), in mV*s of converter voltage."""
    t = np.append(r["t"], np.inf) / 1e6
    i = sine(r) * (np.clip(t[1:], start, end) - np.clip(t[:-1], start, end))
    return i.clip(0).sum(), -i.clip(None, 0).sum()


def pauses(r, off):
    """Start and end (s) of each long stretch with the sine strength at zero."""
    live = np.flatnonzero(r["dac2"] > 0)
    live = live[live + 1 < len(r["t"])]
    start, end = r["t"][live[:-1] + 1] / 1e6, r["t"][live[1:]] / 1e6
    long = end - start > 0.5 * off
    return start[long], end[long]


def first_wave_starts(hz, pulse_hz=5):
    """The sine wave starts part-way through: 15% of a wave plus one pulse period."""
    return -((0.15 / hz + 1 / pulse_hz) % (1 / hz))


def shape():
    """The wave has the set frequency and strength, follows a sine, and goes both ways."""
    for hz, mA in ((0.5, 1), (2.5, 1), (2.5, 2), (7, 0.5), (15, 0.1)):
        s = NerveBlock(SP17=hz, SP15=mA, SP18=30)
        r = s.run(6)
        top, step = dac_mv(mA), 0.01 / hz
        t = np.arange(1, 5, 0.0007)
        got = sine(r)[np.searchsorted(r["t"], t * 1e6, "right") - 1]
        # the firmware holds each of 100 points for one step, so allow a step of time error either way
        near = [top * np.sin(2 * math.pi * hz * (t - first_wave_starts(hz) + d * step)) for d in np.linspace(-0.2, 1.2, 8)]
        off = max((np.min(near, 0) - got).max(), (got - np.max(near, 0)).max())
        if off > 0.01 * top + 2:
            yield f"{hz} Hz, {mA} mA: off a sine by {off:.0f} of {top:.0f} mV"


def limits():
    """Neither output ever goes above its own set strength."""
    for c in ({}, dict(SP17=10, SP03=1000), dict(SP17=15), dict(SP17=12, SP04=100, SP03=850), dict(SP17=7.6)):
        for pulse, block in ((0.2, 2), (5, 0.5)):
            r = NerveBlock(SP02=pulse, SP13=5, SP15=block, **c).run(20)
            for name, mA in (("dac1", pulse), ("dac2", block)):
                if r[name].max() > dac_mv(mA) + 2:
                    yield f"{c} {name} set to {dac_mv(mA):.0f} mV reaches {r[name].max():.0f}"


def updates():
    """Every converter update is sent, with its own value."""
    for c in ({}, dict(SP17=10, SP03=1000), dict(SP17=15), dict(SP17=12, SP04=100, SP03=850), dict(SP17=7.6)):
        for wait in (0, 20):
            s = NerveBlock(**c)
            s.delay(wait)
            s.run(20)
            sent, dropped, mixed_up = s.link()
            if dropped or mixed_up:
                yield f"{c}, {wait} us delay: {dropped} dropped, {mixed_up} sent with the wrong value, of {sent + dropped}"


def balance():
    """After the first train, each way carries the same charge, within 1%."""
    for hz, on, off in ((2.5, 10, 10), (2.5, 30, 0), (0.5, 1, 1), (0.5, 3, 1), (2.5, 1, 1), (3, 1, 2), (0.7, 1, 2), (10, 7, 3)):
        r = NerveBlock(SP17=hz, SP18=on, SP19=off).run(120)
        if off:                                  # measure from one pause to a later one
            stops, _ = pauses(r, off)
            if len(stops) < 2:
                yield f"{hz} Hz, {on} s on, {off} s off: no pauses found"
                continue
            a, b = stops[0], stops[-1]
        else:
            a = first_wave_starts(hz) + 2 / hz
            b = a + 100 / hz
        pos, neg = charge(r, a, b)
        if abs(pos - neg) > 0.01 * (pos + neg):
            yield f"{hz} Hz, {on} s on, {off} s off: {100 * pos / (pos + neg):.0f}% one way"


def trains():
    """On and off times match the settings to within one wave."""
    for hz, on, off in ((2.5, 10, 10), (2.5, 5, 20), (10, 1, 3), (15, 4, 2)):
        r = NerveBlock(SP17=hz, SP18=on, SP19=off).run(3 * (on + off))
        stops, resumes = pauses(r, off)
        if len(stops) < 2:
            yield f"{hz} Hz, {on} s on, {off} s off: no pauses found"
            continue
        pause, period = resumes - stops, np.diff(stops)
        if abs(pause - off).max() > 1 / hz or abs(period - on - off).max() > 1 / hz:
            yield f"{hz} Hz, {on} s on, {off} s off: pauses {pause.round(2)}, repeats {period.round(2)}"


def switching():
    """The wave changes direction, and stops, only when its strength is at or near zero."""
    for hz in (0.5, 2.5, 7, 15):
        r = NerveBlock(SP17=hz, SP15=2).run(12)
        flips = np.flatnonzero((np.diff(r["ch3"]) != 0) | (np.diff(r["ch4"]) != 0))
        worst = r["dac2"][flips[1:] + 1].max()
        if worst > 0.1 * dac_mv(2):
            yield f"{hz} Hz: direction changes at {worst:.0f} mV"


def both():
    """Pulses on CH1/CH2 keep both directions while the wave runs, and nothing stays on after a stop."""
    s = NerveBlock()
    r = s.run(8)
    on = r["pulse_on"] == 1
    if not ((r["ch1"] == 1) & (r["ch2"] == -1) & on).any() or not ((r["ch1"] == -1) & (r["ch2"] == 1) & on).any():
        yield "pulses go one way only"
    s.stop()
    if s.still_on():
        yield f"{s.still_on()} outputs still on after a stop"


RULES = [shape, limits, updates, balance, trains, switching, both]

if __name__ == "__main__":
    for rule in RULES:
        print(json.dumps({rule.__name__: list(rule())}), flush=True)
