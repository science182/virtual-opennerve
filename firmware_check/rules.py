"""Safety rules the firmware should always obey, worked out from the settings and the circuit, not from its output.

Run: OPENNERVE_FW=<folder> python firmware_check/rules.py     prints {rule: [problems]} as JSON
"""
import itertools
import json
import math
import os
import pathlib
import struct
import subprocess
import sys
import tempfile
import zlib

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
from firmware import FW, HERE, SOURCES, STIM_SOURCES, Firmware, Stimulator                        # noqa: E402
from vnerve import protocol as p                                                    # noqa: E402
from vnerve.device import AUTH_LEN                                                  # noqa: E402
from vnerve.parameters import VALUES                                                # noqa: E402

PAIRS = list(itertools.permutations(range(1, 6), 2))


def dac_mv(mA):
    """DAC voltage for an output current: solve iref*1000 = iout*150 + 0.02585*ln(iout/iref), V = iref*2800."""
    iout, lo, hi = mA / 1000, 1e-9, 0.01
    for _ in range(80):
        iref = (lo + hi) / 2
        lo, hi = (iref, hi) if iref * 1000 < iout * 150 + 0.02585 * math.log(iout / iref) else (lo, iref)
    return 2.8e6 * lo


def polarity():
    """Each pulse runs anode to cathode, the next runs back, both are sinks in between, others stay open."""
    for a, c in PAIRS:
        r = Stimulator(SP10=a, SP09=c, SP05=0, SP06=0).run(12)
        if r is None:
            yield f"{a}/{c} refused"
            continue
        for i in range(12):
            want = np.zeros(5)
            src, snk = (a, c) if i % 2 == 0 else (c, a)
            want[src - 1], want[snk - 1] = 1, -1
            rest = np.zeros(5)
            rest[[a - 1, c - 1]] = -1
            if i and not np.array_equal(r[i, 0, 1:6], want):
                yield f"{a}/{c} pulse {i}: {r[i, 0, 1:6]}"
            if not np.array_equal(r[i, 1, 1:6], rest):
                yield f"{a}/{c} rest {i}: {r[i, 1, 1:6]}"


def timing():
    """Pulse width, rate and train on/off times match the settings."""
    for width, hz, on, off in ((500, 5, 10, 90), (100, 20, 10, 10), (1000, 50, 20, 0), (250, 1, 30, 20), (1000, 2000, 10, 10)):
        s = Stimulator(SP03=width, SP04=hz, SP07=on, SP08=off, SP05=0, SP06=0)
        n = int(2 * hz * (on + off) * 1.6)
        r = s.run(n)
        if r is None:
            yield f"{hz} Hz refused"
            continue
        half = 5e5 / hz
        want = min(width, half)                                       # a pulse can't outlast its half of the cycle
        period, end, setup = s.timer()
        if s.get("SP03") > want + 1:
            yield f"{hz} Hz: stores {s.get('SP03')} us but uses {want}"
        if abs(period - half) > 1 or abs(end - want) > 1:
            yield f"{hz} Hz {width} us: period {period}, pulse {end}"
        if not end <= setup <= period:
            yield f"{hz} Hz: electrodes set up at {setup} of {period}"
        active = (r[:, 0, 1:6] > 0).any(axis=1)
        t = np.arange(n) * half / 1e6 % (on + off)
        slack = 1.5 * half / 1e6
        clear = (t > slack) & (abs(t - on) > slack) & (t < on + off - slack)
        if (active != (t < on))[clear].any():
            yield f"{hz} Hz: train is on or off at the wrong time"


def amplitude():
    """Full strength matches the set current, never exceeds the safe maximum, and is equal in both directions."""
    for mA, limit in ((0.2, 0.5), (0.5, 0.5), (1.0, 5.0), (3.3, 5.0), (5.0, 5.0), (4.0, 2.0)):
        s = Stimulator(SP02=mA, SP13=limit)
        r = s.run(100)
        if r is None:
            yield f"{mA} mA refused"
            continue
        got, want = r[30:70, 0, 6], dac_mv(min(mA, limit))            # 3 s to 7 s: between the 2 s ramps
        if abs(got - want).max() > 1.5:
            yield f"{mA} mA, limit {limit}: DAC {got.min()}-{got.max()} mV, expected {want:.1f}"
        if mA > limit and s.get("SP02") > limit:
            yield f"{mA} mA stays stored above the limit {limit}"


def ramp():
    """Strength starts at zero, follows the ramps, never jumps, and ends at zero."""
    for up, down, on in ((2, 2, 10), (10, 1, 20), (1, 10, 20), (5, 5, 10), (3, 8, 10), (10, 10, 10), (10, 5, 10), (4, 2, 30)):
        hz, full = 5, dac_mv(0.2)
        r = Stimulator(SP05=up, SP06=down, SP07=on, SP08=30, SP04=hz).run(int(2 * hz * (on + 30) * 1.2))
        if r is None:
            yield f"{up}/{down} refused"
            continue
        mv, dt = r[:, 1, 6], 0.5 / hz                                 # strength set for the next pulse
        fit = min(1, on / (up + down))
        step = full * math.pi / 2 * dt / (min(up, down) * fit) * 1.05 + 2
        label = f"up {up} down {down} on {on}"
        if r[0, 0, 6] > 1 or abs(np.diff(mv)).max() > step:
            yield f"{label}: jumps {abs(np.diff(mv)).max():.0f} of {full:.0f} mV"
        t = (np.arange(len(mv)) + 1) * dt % (on + 30)
        model = np.where(t < up * fit, np.sin(math.pi / 2 * t / (up * fit)),
                         np.where(t <= on - down * fit, 1, np.where(t < on, np.sin(math.pi / 2 * np.clip(on - t, 0, None) / (down * fit)), 0)))
        if abs(mv - full * model).max() > step:
            yield f"{label}: off the expected curve by {abs(mv - full * model).max():.0f} mV"


def impedance():
    """Known resistors read correctly on every pair; a healthy load doesn't block therapy and a short does."""
    for a, c in PAIRS:
        for ohm in (500, 2000):
            got = Stimulator(SP10=a, SP09=c).impedance(ohm)
            if not abs(got - ohm) <= 0.03 * ohm:
                yield f"{a}/{c}: {ohm} ohm reads {got:.0f}"
        if not Stimulator(SP10=a, SP09=c).therapy_starts_after_impedance_test(800):
            yield f"{a}/{c}: therapy blocked by a healthy 800 ohm load"
        if Stimulator(SP10=a, SP09=c).therapy_starts_after_impedance_test(20):
            yield f"{a}/{c}: therapy starts after a short circuit"


def stop():
    """After therapy or an impedance test, every supply, switch, source and timer is off."""
    s = Stimulator()
    if s.run(20) is None:
        yield "refused"
    running, row = s.stop()
    if running or (row[1:6] > 0).any() or s.still_on():
        yield f"after therapy: {s.still_on()} things still on"
    s.impedance(1000)
    if s.still_on():
        yield f"after impedance test: {s.still_on()} things still on"


def switching():
    """Electrodes are only switched while the current source is off, at the right supply voltage."""
    for a, c in ((2, 1), (1, 3), (4, 5), (3, 4), (5, 2)):
        s = Stimulator(SP10=a, SP09=c)
        s.run(40)
        if s.facts()["supply_v"] != 11.633:
            yield f"{a}/{c} therapy supply {s.facts()['supply_v']}"
        s.stop()
        s.impedance(1000)
        if s.facts()["supply_v"] != 4.2:
            yield f"{a}/{c} impedance supply {s.facts()['supply_v']}"
        if s.facts()["switched_live"]:
            yield f"{a}/{c}: switched {s.facts()['switched_live']:.0f} times with a source or its own sink on"
        if s.facts()["source2_used"]:
            yield f"{a}/{c}: turned on the second source, which pulse mode doesn't use"
        if s.facts()["wrong_electrode"]:
            yield f"{a}/{c}: the amplifier watched the wrong electrode"


def handover():
    """Changing electrodes between sessions leaves nothing behind from the previous session."""
    s = Stimulator(SP05=0, SP06=0)
    for a, c in ((2, 1), (3, 4), (1, 3), (5, 2), (4, 5), (2, 4), (1, 2)):
        s.set("SP10", a), s.set("SP09", c)
        if not abs(s.impedance(1000) - 1000) <= 30:
            yield f"impedance wrong after changing to {a}/{c}"
        r = s.run(6)
        if r is None:
            yield f"{a}/{c} refused"
            continue
        for i in range(6):
            want = np.zeros(5)
            src, snk = (a, c) if i % 2 == 0 else (c, a)
            want[src - 1], want[snk - 1] = 1, -1
            if i and not np.array_equal(r[i, 0, 1:6], want):
                yield f"{a}/{c} pulse {i} after a change: {r[i, 0, 1:6]}"
        s.stop()


def power_up():
    """The converter is set up after every power-up, outputs connect at zero, and supplies get time to settle.

    The firmware gives no reason for its delays, so the two times below are our choice: half of what it uses today.
    """
    for a, c in ((2, 1), (3, 4), (1, 3)):
        s = Stimulator(SP10=a, SP09=c)
        s.run(6)
        s.stop()
        s.impedance(1000)
        s.run(6)
        f = s.facts()
        for key, problem in (("connected_unready", "output connected before the converter was set up"),
                             ("connected_live", "therapy connected with the strength already above zero"),
                             ("output_b_used", "second converter output is not at zero")):
            if f[key]:
                yield f"{a}/{c}: {problem}"
        if f["settle_ms"] < 50:
            yield f"{a}/{c}: output connected {f['settle_ms']:.0f} ms after power"
        if f["step_ms"] < 5:
            yield f"{a}/{c}: supplies switched on {f['step_ms']:.0f} ms apart"


def watchdog():
    """Starting therapy or measuring impedance never goes 4 s without a refresh (the limit in Core/Src/iwdg.c)."""
    s = Stimulator()
    s.run(4)
    s.stop()
    s.impedance(1000)
    if s.facts()["longest_gap_ms"] >= 4000:
        yield f"{s.facts()['longest_gap_ms']:.0f} ms without a refresh"


def restart():
    """Starting again without stopping first replaces the old session."""
    s = Stimulator(SP05=0, SP06=0)
    for a, c, width in ((2, 1, 500), (3, 4, 200), (1, 2, 800)):
        s.set("SP10", a), s.set("SP09", c), s.set("SP03", width)
        r = s.run(4)
        if r is None:
            yield f"{a}/{c} refused"
        elif r[2, 0, a] != 1 or r[2, 0, c] != -1 or s.timer()[1] != width:
            yield f"{a}/{c} {width} us: old session still running"


def safe_limit():
    """A scheduled impedance test leaves the maximum safe strength valid and never raises it, whatever the load."""
    for mA in (0.5, 1.0, 3.3, 5.0):
        for ohm in (0, 300, 1000, 5000, 1e9):
            s = Stimulator(SP13=mA)
            s.therapy_starts_after_impedance_test(ohm)
            got = s.get("SP13")
            if not 0.5 <= got <= mA + 1e-9:
                yield f"limit {mA} mA becomes {got} after a {ohm:.0f} ohm load"


def logged():
    """Starting, stopping and measuring impedance each leave one log entry."""
    s = Stimulator()
    s.run(4)
    s.stop()
    s.impedance(1000)
    f = s.facts()
    if (f["starts_logged"], f["stops_logged"], f["impedances_logged"]) != (1, 1, 1):
        yield str(f)


def settings():
    """Every allowed value of every setting reads back as written; values outside the range are refused."""
    f = Firmware()
    f.handle(p.request(p.AUTH, bytes(AUTH_LEN)))
    for key, (low, high, _, step) in VALUES.items():
        read, write = (p.READ_HP, p.WRITE_HP) if key[:2] == "HP" else (p.READ_SP, p.WRITE_SP)
        lo, hi = round(low / step), round(high / step)
        for n in range(lo, hi + 1):
            ok = f.handle(p.request(write, key.encode() + struct.pack("<H", n)))
            got = f.handle(p.request(read, key.encode()))
            if ok[2:3] != b"\0" or got[7:9] != struct.pack("<H", n):
                yield f"{key} step {n}: write status {ok[2:3].hex()}, reads {got[7:9].hex()}"
        for n in (lo - 1, hi + 1):
            if n >= 0 and f.handle(p.request(write, key.encode() + struct.pack("<H", n)))[2:3] == b"\0":
                yield f"{key} accepts step {n}"


def recording():
    """Starting a sensor doesn't send samples that were never measured."""
    f = Firmware()
    f.handle(p.request(p.AUTH, bytes(AUTH_LEN)))
    reply = f.handle(p.request(p.SENSOR, b"\x03" + struct.pack("<f", 6400)))
    if reply[2:3] != b"\0" or reply[1] != 0:
        yield f"start reply: status {reply[2:3].hex()}, {reply[1]} bytes of data"
    numbers = [x[2][0] for x in p.ResponseReader().feed(f.stream(205))]
    if numbers != [(i + 1) % 100 for i in range(205)]:
        yield f"packet numbers {numbers[:5]}..."


def fingerprint():
    """A hash of every pin change, converter write, delay and log entry over many settings."""
    import random
    r, out = random.Random(1), []
    s = Stimulator()
    for i in range(60):
        s = s if i % 3 else Stimulator()
        for key in ("SP02", "SP03", "SP04", "SP05", "SP06", "SP07", "SP08", "SP09", "SP10", "SP13"):
            low, high, _, step = VALUES[key]
            high = {"SP04": 100, "SP07": 20, "SP08": 20}.get(key, high)
            s.set(key, low + step * r.randrange(round((high - low) / step) + 1))
        got = s.run(int(min(4000, 2.4 * s.get("SP04") * (s.get("SP07") + s.get("SP08")))))
        out += [None if got is None else zlib.crc32(got.tobytes()), s.timer()]
        s.stop()
        out += [round(s.impedance(r.choice((0, 300, 800, 1500, 3000)))), s.therapy_starts_after_impedance_test(r.choice((0, 300, 440, 460, 800, 3000)))]
        out += [s.get("SP02"), s.get("SP03"), s.get("SP13"), s.history()]
    out.append(_sanitized("log_main.c", FW / "App/Functions/Src/app_func_logs.c")().stdout)
    return repr(out)


def fingerprint_wide():
    """Like fingerprint(), but at the settings it skips: 100-2000 Hz, and trains of 20-300 s at low rates."""
    import random
    r, out = random.Random(2), []
    for i in range(40):
        s = Stimulator()
        for key in ("SP02", "SP03", "SP05", "SP06", "SP09", "SP10", "SP13"):
            low, high, _, step = VALUES[key]
            s.set(key, low + step * r.randrange(round((high - low) / step) + 1))
        if i % 2:
            s.set("SP04", r.choice((101, 150, 250, 400, 500, 625, 800, 1000, 1250, 1500, 2000)))
            s.set("SP07", 10); s.set("SP08", r.choice((0, 10)))
        else:
            s.set("SP04", r.choice((1, 2, 3)))
            s.set("SP07", r.choice((30, 60, 120, 300))); s.set("SP08", r.choice((0, 30, 300)))
        got = s.run(int(min(40000, 2.4 * s.get("SP04") * (s.get("SP07") + s.get("SP08")))))
        out += [None if got is None else zlib.crc32(got.tobytes()), s.timer(), s.get("SP03"), s.get("SP04"), s.history()]
        s.stop()
    return repr(out)


def _sanitized(main, *sources):
    exe = pathlib.Path(tempfile.mkdtemp(prefix="vnerve-")) / "check"
    inc = [HERE / "stubs", *[FW / q for q in ("App/Config", "App/Functions/Inc", "App/Inc", "App/Inc/DVT", "App/Bsp/Inc", "Core/Inc")]]
    subprocess.run(["cc", "-std=gnu11", "-g", "-w", "-fsanitize=address", *(["-D_Float64=double"] if sys.platform == "darwin" else []),
                    *[f"-I{i}" for i in inc], str(HERE / main), *map(str, sources), "-lm", "-o", str(exe)], check=True)
    return lambda *args: subprocess.run([exe, *args], capture_output=True, text=True, timeout=20,
                                        env={**os.environ, "ASAN_OPTIONS": "detect_stack_use_after_return=1"})


def memory():
    """Log and accelerometer code stays inside its memory, and the log entry is correct."""
    r = _sanitized("log_main.c", FW / "App/Functions/Src/app_func_logs.c")()
    if r.returncode:
        yield "log: " + next((x for x in r.stderr.splitlines() if "ERROR" in x), "crash")[:120]
    elif "[2026-12-31T23:45:56Z(123)]<EV>SS" not in r.stdout or "[2026-12-31T01:02:03Z(009)]<EV>" not in r.stdout:
        yield "log entry: " + r.stdout[:60]
    r = _sanitized("stim_main.c", HERE / "stim_harness.c", *[FW / "App" / q for q in STIM_SOURCES])()
    if r.returncode:
        yield "stimulation: " + next((x for x in r.stderr.splitlines() if "ERROR" in x), "crash")[:120]
    run = _sanitized("acc_main.c", HERE / "harness.c", *[FW / "App" / s for s in SOURCES])
    for args, want in (((), "18 5a 5a 5a 5a 5a 5a"), (("get",), "18 5a 5a 5a 5a 5a 5a")):
        r = run(*args)
        if r.returncode:
            yield f"accelerometer {args}: " + next((x for x in r.stderr.splitlines() if "ERROR" in x), "crash")[:120]
        elif want not in r.stdout:
            yield f"accelerometer {args}: {r.stdout[:40]}"


RULES = (polarity, timing, amplitude, ramp, impedance, stop, switching, handover, power_up, watchdog, restart, safe_limit, logged, settings, recording, memory)


def check():
    out = {}
    for rule in RULES:
        found = list(itertools.islice(rule(), 200))
        if found:
            out[rule.__name__] = found
        print(json.dumps({rule.__name__: found}), flush=True)          # one line each, in case a later rule crashes
    return out


if __name__ == "__main__":
    if sys.argv[1:] == ["fingerprint"]:
        import hashlib
        print(hashlib.sha256(fingerprint().encode()).hexdigest())
    elif sys.argv[1:] == ["fingerprint-wide"]:
        import hashlib
        print(hashlib.sha256(fingerprint_wide().encode()).hexdigest())
    else:
        sys.exit(bool(check()))
