"""The 18 rules frozen in ../PULSEPAL_RULES_FROZEN.md, checked on the unmodified Pulse Pal 3 firmware.
Each rule returns a list of problems; an empty list means the rule holds. Times: µs in scripts, cycles of 10 µs in rules."""
import hashlib, random, struct, sys
import pulsepal
SEEN = []          # every run's output, for the behaviour fingerprint

US = 1000          # ns per µs
CYC = 10 * US      # ns per timer cycle
T0 = 6_000_000     # µs: the device has finished starting (its splash screen ends at about 3.6 s)
ZERO = 32768
BYTE = {1, 12, 13, 14, 15, 16, 18, 128}
U16 = {2, 3, 17}
EXE = None


def op(code, data=b""):
    return bytes([213, code]) + data


def param(code, ch, value):
    fmt = "<B" if code in BYTE else "<H" if code in U16 else "<I"
    return op(74, bytes([code, ch]) + struct.pack(fmt, value))


def custom(idx, times, volts):
    return op(95, bytes([idx]) + struct.pack("<I", len(times)) + struct.pack(f"<{len(times)}I", *times) + struct.pack(f"<{len(volts)}H", *volts))


class Run:
    def __init__(self, steps, end):
        """steps: (µs after T0, 'serial', bytes) | (µs, 'edge', line, 'rise'|'fall') | (µs, 'raw', text)"""
        global EXE
        EXE = EXE or pulsepal.build()
        lines = [f"end {T0 + end}", f"{T0} serial " + op(103).hex()]
        for s in steps:
            t = T0 + 1000 + s[0]
            if s[1] == "serial": lines.append(f"{t} serial {s[2].hex()}")
            elif s[1] == "gap": lines.append(f"{t} serialgap {s[2]} {s[3].hex()}")
            elif s[1] == "edge": lines.append(f"{t} edge {s[2]} {s[3]}")
            elif s[1] == "click": lines.append(f"{t} click")
        r = pulsepal.run("\n".join(lines) + "\n", EXE)
        SEEN.append(hashlib.sha256((r.stdout + str(r.returncode)).encode()).hexdigest())
        self.stderr, self.code = r.stderr, r.returncode
        self.dac, self.tx, self.screen = [], [], []
        for x in r.stdout.splitlines():
            k, t, *rest = x.split(" ", 2)
            t = int(t) - (T0 + 1000) * US        # ns after the first step's time base
            if k == "D": ch, code = rest[0].split(); self.dac.append((t, int(ch), int(code)))
            elif k == "S": self.tx.append((t, bytes.fromhex(rest[0]) if rest else b""))
            elif k == "L": self.screen.append((t, rest[0] if rest else ""))
        self.tx = [x for x in self.tx if x[0] >= 0]   # drop the handshake's reply
        self.ok = r.returncode == 0 and "AddressSanitizer" not in r.stderr

    def replies(self):
        return b"".join(b for _, b in self.tx)

    def level(self, ch, t):
        v = ZERO
        for tt, c, code in self.dac:
            if c == ch and tt <= t: v = code
        return v

    def segs(self, ch, t1=10**15):
        """(start ns, end ns, code) for each period at a level other than the one before it, on channel ch."""
        ev = [(t, code) for t, c, code in self.dac if c == ch and t >= 0]
        return [(t, ev[i + 1][0] if i + 1 < len(ev) else t1, code) for i, (t, code) in enumerate(ev)]

    def pulses(self, ch, rest=ZERO):
        return [(round(a / CYC, 1), round((b - a) / CYC, 1), c) for a, b, c in self.segs(ch) if c != rest]


def near(a, b, tol=1.0):
    return abs(a - b) <= tol


def params(run):
    """The 178 bytes op 93 sends, decoded."""
    b = run.tx[-1][1]
    times = struct.unpack("<32I", b[:128]); v = struct.unpack("<12H", b[128:152])
    names = ["ph1", "ipi_phase", "ph2", "ipi", "burst", "burst_gap", "train", "delay"]
    p = {n: times[4 * i:4 * i + 4] for i, n in enumerate(names)}
    p |= {"v1": v[0:4], "v2": v[4:8], "rest": v[8:12], "biphasic": b[152:156], "custom": b[156:160],
          "target": b[160:164], "loop": b[164:168], "link1": b[168:172], "link2": b[172:176], "modes": b[176:178]}
    return p


def train(ch=1, **kw):
    """op 74s for one channel: names as in params()."""
    code = {"biphasic": 1, "v1": 2, "v2": 3, "ph1": 4, "ipi_phase": 5, "ph2": 6, "ipi": 7, "burst": 8, "burst_gap": 9,
            "train": 10, "delay": 11, "link1": 12, "link2": 13, "custom": 14, "target": 15, "loop": 16, "rest": 17, "continuous": 18}
    return b"".join(param(code[k], ch, v) for k, v in kw.items())


def r1():
    r = Run([(0, "serial", op(94))], 20_000)
    b = r.replies()
    bad = []
    hs = Run([], 10_000)
    if not hs.ok: bad.append("crash")
    full = b
    if len(full) < 10 or full[0] != 3 or struct.unpack("<I", full[1:5])[0] != 10 or full[5] != 4 or struct.unpack("<I", full[6:10])[0] != 10000:
        bad.append(f"op 94 replied {full.hex()}")
    return bad


def r2():
    r = Run([(0, "edge", 1, "rise"), (2000, "edge", 1, "fall"), (5000, "edge", 2, "rise"), (7000, "edge", 2, "fall"),
             (20_000, "serial", op(101))], 40_000)
    bad = [f"output {c} changed to {code} at {t / US:.0f} us" for t, c, code in r.dac if t >= -2_000_000_000]
    s = r.replies()
    if len(s) != 29: bad.append(f"op 101 sent {len(s)} bytes")
    else:
        edges = struct.unpack("<2I", s[1:9]); starts = struct.unpack("<4I", s[9:25])
        if edges != (1, 1) or any(starts): bad.append(f"status edges {edges} starts {starts}")
    return bad


def r3():
    r = Run([(0, "serial", train(ph1=20, ipi=30, train=260, v1=52000)), (5000, "serial", op(77, b"\x01"))], 20_000)
    p = r.pulses(1)
    bad = []
    if len(p) != 6: bad.append(f"{len(p)} pulses, expected 6 (period 50 cycles in a 260-cycle train): {p}")
    for i, (t, w, c) in enumerate(p):
        if c != 52000: bad.append(f"pulse {i} code {c}")
        if i < 5 and not near(w, 20): bad.append(f"pulse {i} lasts {w} cycles")
        if i and not near(t - p[i - 1][0], 50): bad.append(f"pulse {i} starts {t - p[i - 1][0]} cycles after the one before")
    return bad


def r4():
    r = Run([(0, "serial", train(biphasic=1, ph1=10, ipi_phase=5, ph2=15, ipi=20, train=100, v1=50000, v2=15000)), (5000, "serial", op(77, b"\x01"))], 20_000)
    s = [(round(a / CYC, 1), round((b - a) / CYC, 1), c) for a, b, c in r.segs(1)]
    want = [(50000, 10), (ZERO, 5), (15000, 15), (ZERO, 20)]
    bad = []
    for i in range(min(7, len(s))):
        c, w = want[i % 4]
        if s[i][2] != c or not near(s[i][1], w): bad.append(f"segment {i}: code {s[i][2]} for {s[i][1]} cycles, expected {c} for {w}")
    if len(s) < 8: bad.append(f"only {len(s)} segments")
    return bad


def r5():
    bad = []
    r = Run([(0, "serial", train(ph1=30, ipi=20, train=120, v1=50000)), (5000, "serial", op(77, b"\x01"))], 20_000)
    p = r.pulses(1)
    if [round(x[1]) for x in p] != [30, 30, 20]: bad.append(f"monophasic, 120-cycle train of 30+20: pulses {p}")
    for dur, n in ((110, 3), (105, 2)):
        r = Run([(0, "serial", train(biphasic=1, ph1=10, ipi_phase=10, ph2=10, ipi=10, train=dur, v1=50000, v2=15000)), (5000, "serial", op(77, b"\x01"))], 20_000)
        got = len([x for x in r.pulses(1) if x[2] == 50000])
        if got != n: bad.append(f"biphasic 30-cycle pulses every 40 in a {dur}-cycle train: {got} pulses, expected {n}")
        last = r.segs(1)[-1][0] / CYC - r.segs(1)[0][0] / CYC if r.segs(1) else 0
        if last > dur + 1: bad.append(f"biphasic {dur}-cycle train: output changes {last} cycles after the start")
    return bad


def r6():
    a = Run([(0, "serial", train(ph1=10, ipi=10, train=40, v1=50000, link1=1)), (5000, "edge", 1, "rise"), (5100, "edge", 1, "fall")], 20_000)
    b = Run([(0, "serial", train(ph1=10, ipi=10, train=40, v1=50000, link1=1, delay=25)), (5000, "edge", 1, "rise"), (5100, "edge", 1, "fall")], 20_000)
    if not a.pulses(1) or not b.pulses(1): return ["no pulses"]
    d = b.pulses(1)[0][0] - a.pulses(1)[0][0]
    bad = [] if near(d, 25) else [f"a 25-cycle delay moved the first pulse by {d} cycles"]
    end_a, end_b = a.segs(1)[-1][0] / CYC, b.segs(1)[-1][0] / CYC
    if not near(end_b - end_a, 25): bad.append(f"the train's end moved by {end_b - end_a} cycles")
    return bad


def r7():
    r = Run([(0, "serial", train(ph1=10, ipi=10, burst=45, burst_gap=100, train=400, v1=50000)), (5000, "serial", op(77, b"\x01"))], 20_000)
    p = r.pulses(1)
    if not p: return ["no pulses"]
    on = [round(t - p[0][0]) for t, _, _ in p]
    want = [0, 20, 145, 165, 290, 310]
    return [] if all(near(a, b) for a, b in zip(on, want)) and len(on) == len(want) else [f"pulse onsets {on}, expected {want}"]


def r8():
    r = Run([(0, "serial", param(17, 2, 40000)), (1000, "serial", train(ch=1, rest=40000, ph1=10, ipi=10, train=60, v1=50000)),
             (5000, "serial", op(77, b"\x01"))], 20_000)
    bad = []
    t2 = [t for t, c, code in r.dac if c == 2 and code == 40000]
    if not t2 or t2[0] > 1000 * US: bad.append(f"idle channel 2 reached the new resting voltage at {t2[0] / US if t2 else None} us")
    s = r.segs(1)
    if s and s[-1][2] != 40000: bad.append(f"channel 1 ends at {s[-1][2]}")
    if any(c not in (40000, 50000) for _, _, c in s): bad.append(f"channel 1 codes {[c for _, _, c in s]}")
    return bad


def r9():
    bad = []
    r = Run([(0, "serial", param(4, 1, 0)), (1000, "serial", param(7, 1, 0)), (2000, "serial", op(93))], 20_000)
    if r.tx[0][1] != b"\x00" or r.tx[1][1] != b"\x00": bad.append(f"zero times replied {r.tx[0][1].hex()}, {r.tx[1][1].hex()}")
    p = params(r)
    if p["ph1"][0] != 1 or p["ipi"][0] != 1: bad.append(f"after refusing 0, phase 1 = {p['ph1'][0]}, inter-pulse = {p['ipi'][0]} cycles")
    r = Run([(0, "serial", train(biphasic=1, ph1=10, ipi_phase=0, ph2=10, v1=50000, v2=15000, train=60)), (1000, "serial", param(7, 1, 0)),
             (5000, "serial", op(77, b"\x01"))], 20_000)
    if r.tx and r.tx[-1][1] != b"\x01": bad.append(f"biphasic inter-pulse 0 replied {r.tx[-1][1].hex()}")
    s = [(round((b - a) / CYC), c) for a, b, c in r.segs(1)]
    if [c for _, c in s[:6]] != [50000, 15000] * 3: bad.append(f"biphasic, no gaps: segments {s[:6]}")
    return bad


def r10():
    bad = []
    before = params(Run([(0, "serial", op(93))], 10_000))
    for name, cmd in (("channel 5", param(2, 5, 40000)), ("channel 0", param(2, 0, 40000)), ("trigger mode 4", param(128, 1, 4)),
                      ("custom train 5", param(14, 1, 5)), ("biphasic 2", param(1, 1, 2)), ("custom loop 2", param(16, 1, 2))):
        r = Run([(0, "serial", cmd + op(94)), (2000, "serial", op(93))], 20_000)
        rep = r.replies()
        if rep[:1] != b"\x00": bad.append(f"{name}: replied {rep[:1].hex()}")
        if rep[1:11][:1] != b"\x03" or len(rep) != 1 + 10 + 178: bad.append(f"{name}: the command after it got {rep[1:11].hex()} ({len(rep)} bytes in all)")
        elif params(r) != before: bad.append(f"{name}: parameters changed")
    r = Run([(0, "serial", op(74, bytes([50, 1, 9, 9, 9, 9]))), (200_000, "serial", op(94))], 300_000)
    rep = r.replies()
    if rep[:1] != b"\x00" or rep[1:2] != b"\x03": bad.append(f"unknown parameter code: replies {rep.hex()}")
    return bad


def r11():
    bad = []
    base = [(0, "serial", train(ph1=10, ipi=40, train=2000, v1=50000))]
    a = Run(base + [(5000, "serial", op(77, b"\x01"))], 30_000)
    b = Run(base + [(5000, "serial", op(77, b"\x01")), (8000, "serial", op(77, b"\x01"))], 30_000)
    if a.dac != b.dac: bad.append("a second soft trigger during the train changed the output")
    c = Run([(0, "serial", train(ph1=10, ipi=40, train=2000, v1=50000, delay=500)), (5000, "serial", op(77, b"\x01")),
             (6000, "serial", op(77, b"\x01"))], 30_000)
    d = Run([(0, "serial", train(ph1=10, ipi=40, train=2000, v1=50000, delay=500)), (5000, "serial", op(77, b"\x01"))], 30_000)
    if c.dac != d.dac: bad.append("a soft trigger during the delay changed the output")
    e = Run([(0, "serial", train(ph1=1000, ipi=10, train=2000, v1=50000)), (5000, "serial", op(77, b"\x01")), (7000, "serial", op(98, b"\x01"))], 30_000)
    s = e.segs(1)
    if not s or s[-1][2] != ZERO or s[-1][0] > 7300 * US: bad.append(f"op 98 mid-pulse: last change {s[-1] if s else None}")
    e = Run([(0, "serial", train(ph1=1000, ipi=10, train=2000, v1=50000)), (5000, "serial", op(77, b"\x01")), (7000, "serial", op(80))], 30_000)
    s = e.segs(1)
    if not s or s[-1][2] != ZERO or s[-1][0] > 7300 * US: bad.append(f"op 80 mid-pulse: last change {s[-1] if s else None}")
    f = Run([(0, "serial", train(ch=2, ph1=10, ipi=10, train=100000, v1=50000) + train(ch=1, v1=60000)), (2000, "serial", op(77, b"\x02")),
             (6000, "serial", op(77, b"\x01") + op(98, b"\x01"))], 30_000)
    if any(c == 1 for _, c, _ in f.dac): bad.append("op 98 sent with op 77 (channel 2 playing) did not cancel channel 1's start")
    return bad


def r12():
    bad = []
    # 95-cycle pulses every 105 cycles: a 2000-cycle train cuts its last pulse (at 1995) at 2000, so its end shows
    r = Run([(0, "serial", train(ph1=95, ipi=10, train=2000, v1=50000)), (5000, "serial", op(77, b"\x01")),
             (5000 + 5600, "serial", param(2, 1, 60000)), (5000 + 6000, "serial", param(10, 1, 500))], 40_000)
    p = r.pulses(1)
    if not p: return ["no pulses"]
    start = p[0][0]
    early = [x for x in p if x[0] - start < 520]; late = [x for x in p if x[0] - start > 640]
    if any(c != 50000 for *_, c in early): bad.append(f"pulses before the voltage change: {early}")
    if any(c != 60000 for *_, c in late): bad.append(f"pulses after the voltage change: {late[:3]}")
    end = r.segs(1)[-1][0] / CYC - start
    if not near(end, 2000): bad.append(f"a new duration sent mid-train moved the train's end to {end:.0f} cycles (started with 2000)")
    r = Run([(0, "serial", train(ph1=10, ipi=90, train=2000, v1=50000)), (5000, "serial", op(77, b"\x01")), (5000 + 5600, "serial", param(4, 1, 20))], 40_000)
    p = r.pulses(1)
    w = [round(x[1]) for x in p]
    if not p or any(x != 10 for x in w[:5]) or any(x != 20 for x in w[-5:]): bad.append(f"phase 1 duration 10 -> 20 mid-train: widths {w[:3]} ... {w[-3:]}")
    r2 = Run([(0, "serial", train(ph1=95, ipi=10, train=2000, v1=50000)), (5000, "serial", op(77, b"\x01")), (6000, "serial", param(10, 1, 500)),
              (40_000, "serial", op(77, b"\x01"))], 60_000)
    p = [x for x in r2.pulses(1) if x[0] * CYC > 39_000 * US]
    if p:
        end2 = r2.segs(1)[-1][0] / CYC - p[0][0]
        if not near(end2, 500): bad.append(f"the next train lasts {end2:.0f} cycles, expected 500")
    else: bad.append("no next train")
    return bad


def r13():
    bad = []
    setup = [(0, "serial", train(ph1=10, ipi=40, train=1000, v1=50000, link1=1))]
    def run(mode, edges, end=30_000):
        return Run(setup + [(500, "serial", param(128, 1, mode))] + [(t, "edge", 1, d) for t, d in edges], end)
    a = run(0, [(5000, "rise"), (5100, "fall")]); b = run(0, [(5000, "rise"), (5100, "fall"), (8000, "rise"), (8100, "fall")])
    if not a.dac: bad.append("normal: no output")
    if a.dac != b.dac: bad.append("normal: an edge during the train changed it")
    for name, mode, edges in (("toggle", 1, [(5000, "rise"), (5100, "fall"), (8000, "rise"), (8100, "fall")]), ("gated", 2, [(5000, "rise"), (8000, "fall")])):
        g = run(mode, edges)
        on = [t for t, _, _ in g.pulses(1)]                 # cycles
        if not on or not (750 <= on[-1] <= 801) or g.segs(1)[-1][2] != ZERO:
            bad.append(f"{name}: pulses {on[:2]} ... {on[-2:]} (cycles; stopping edge at 800)")
    return bad


def r14():
    r = Run([(0, "serial", train(ph1=10, ipi=40, train=100000, v1=50000, link1=1))] + [(t, "edge", 1, d) for t0 in (3000, 5000, 7000) for t, d in ((t0, "rise"), (t0 + 200, "fall"))]
            + [(10_000, "serial", op(101)), (12_000, "serial", op(101))], 20_000)
    rep = [b for _, b in r.tx if len(b) == 29]
    if len(rep) != 2: return [f"op 101 replies {[len(b) for _, b in r.tx]}"]
    bad = []
    e, s = struct.unpack("<2I", rep[0][1:9]), struct.unpack("<4I", rep[0][9:25])
    if e != (3, 0) or s != (1, 0, 0, 0) or rep[0][0] & 1 != 1: bad.append(f"first status: playing {rep[0][0]:04b}, edges {e}, starts {s}")
    if any(struct.unpack("<6I", rep[1][1:25])): bad.append(f"second status counts {struct.unpack('<6I', rep[1][1:25])}")
    return bad


def r15():
    bad = []
    r = Run([(0, "serial", custom(0, [0, 50, 120], [40000, 50000, 60000])), (1000, "serial", train(custom=1, ph1=10, train=30)), (5000, "serial", op(77, b"\x01"))], 20_000)
    p = r.pulses(1)
    if r.tx and r.tx[0][1] != b"\x01": bad.append(f"op 95 replied {r.tx[0][1].hex()}")
    on = [round(t - p[0][0]) for t, _, _ in p] if p else []
    if on != [0, 50, 120] or [c for *_, c in p] != [40000, 50000, 60000] or any(not near(w, 10) for _, w, _ in p):
        bad.append(f"custom train, not looping, train duration 30: pulses {p}")
    e = Run([(0, "serial", op(95, bytes([0]) + struct.pack("<I", 0)))], 10_000)
    if e.replies()[:1] != b"\x00": bad.append(f"an empty custom train: replied {e.replies().hex()}")
    return bad


def r16():
    bad = []
    r = Run([(0, "serial", custom(0, [0, 10, 40], [45000, 45000, 45000])), (1000, "serial", train(custom=1, biphasic=1, ph1=10, ipi_phase=5, ph2=10, train=1000)),
             (5000, "serial", op(77, b"\x01"))], 20_000)
    s = [(round(a / CYC - r.segs(1)[0][0] / CYC), c) for a, b, c in r.segs(1)] if r.segs(1) else []
    if 20536 not in [c for _, c in s]: bad.append(f"phase 2 of a 45000 custom pulse: codes {sorted({c for _, c in s})}, expected 20536")
    ons = [t for t, c in s if c == 45000]
    if ons != [0, 40]: bad.append(f"biphasic custom pulses at 0, 10, 40 (each 25 long): phase 1 starts at {ons}")
    r = Run([(0, "serial", custom(0, [0, 30], [50000, 55000])), (1000, "serial", train(custom=1, loop=1, ph1=10, train=150)), (5000, "serial", op(77, b"\x01"))], 20_000)
    p = r.pulses(1)
    on = [round(t - p[0][0]) for t, _, _ in p] if p else []
    if on[:6] != [0, 30, 40, 70, 80, 110]: bad.append(f"looping train [0, 30], 10-cycle pulses: onsets {on}")
    if on and on[-1] > 150: bad.append(f"looping train runs past its duration: {on}")
    r = Run([(0, "serial", custom(0, [0, 30], [50000, 50000])), (1000, "serial", train(custom=1, loop=1, ph1=10, train=100000)), (5000, "serial", op(77, b"\x01")),
             (8000, "serial", custom(0, [0], [50000]))], 30_000)
    s = r.segs(1)
    if not s or s[-1][2] != ZERO or s[-1][0] > 8500 * US: bad.append(f"loading the playing custom train: last change {s[-1:] if s else None}")
    return bad


def r17():
    bad = []
    base = Run([(0, "serial", op(93))], 10_000).tx[-1][1]
    def set92(v1):
        b = bytearray(base[:168] + b"\x00" * 4 + base[168:])
        struct.pack_into("<H", b, 128, v1)          # phase 1 voltage, output channel 1
        b[180] = 0; b[181] = 3                     # trigger modes: 1 normal, 2 param sync (kept)
        return op(92, bytes(b))
    pre = [(0, "serial", param(128, 2, 3) + train(ph1=10, ipi=40, train=200, v1=50000))]
    r = Run(pre + [(2000, "serial", set92(60000)), (3000, "serial", op(77, b"\x01")), (8000, "edge", 2, "rise"), (8100, "edge", 2, "fall"),
                   (12_000, "serial", op(77, b"\x01"))], 20_000)
    first = [c for t, _, c in r.pulses(1) if t * CYC < 8000 * US]
    later = [c for t, _, c in r.pulses(1) if t * CYC > 11_000 * US]
    if set(first) != {50000}: bad.append(f"after a stored op 92, before the edge: codes {set(first)}")
    if set(later) != {60000}: bad.append(f"after the edge: codes {set(later)}")
    if any(8000 * US < t < 11_000 * US for t, _, _ in r.dac): bad.append("the param sync edge started an output")
    r = Run(pre + [(0, "serial", param(10, 1, 1000)), (2000, "serial", set92(60000)), (3000, "serial", op(77, b"\x01")), (6000, "edge", 2, "rise"),
                   (6100, "edge", 2, "fall"), (16_000, "serial", op(77, b"\x01"))], 25_000)
    during = [c for t, _, c in r.pulses(1) if t * CYC < 13_000 * US]
    after = [c for t, _, c in r.pulses(1) if t * CYC > 15_000 * US]
    if set(during) != {50000}: bad.append(f"a train playing at the edge: codes {set(during)}")
    if set(after) != {60000}: bad.append(f"the train after it: codes {set(after)}")
    return bad


def r18():
    bad = []
    r = Run([(0, "serial", train(ph1=10, ipi=40, train=100000, v1=50000)), (2000, "serial", op(77, b"\x01")), (5000, "serial", op(74, bytes([2, 1, 0x10])))], 400_000)
    fail = [t for t, x in r.screen if "COMM" in x]
    if not fail: bad.append(f"a cut-short op 74: screen {r.screen[-1:]}")
    else:
        odd = {code for t, c, code in r.dac if code not in (ZERO, 50000)}
        if odd: bad.append(f"a cut-short op 74 (phase 1 voltage): codes {odd} played")
        late = [(t, c, code) for t, c, code in r.dac if t > fail[0] and code != ZERO]
        if late or r.level(1, fail[0] + 1) != ZERO: bad.append(f"after the comm failure: {late[:3]}, channel 1 at {r.level(1, fail[0] + 1)}")
    rnd = random.Random(7)
    crashes = 0
    for i in range(40):
        steps, t = [], 0
        for _ in range(rnd.randrange(1, 12)):
            kind = rnd.random()
            if kind < 0.4: data = op(rnd.choice([74, 91, 92, 95, 73, 75, 76, 77, 79, 82, 85, 90, 93, 94, 96, 98, 99, 101, 102]), bytes(rnd.randrange(256) for _ in range(rnd.randrange(0, 40))))
            elif kind < 0.7: data = (lambda c: param(c, rnd.randrange(0, 7), rnd.randrange(0, 256 if c in BYTE else 2**16 if c in U16 else 2**32)))(rnd.choice([1, 2, 3, 4, 7, 8, 10, 11, 12, 14, 15, 16, 17, 18, 128]))
            else: data = bytes(rnd.randrange(256) for _ in range(rnd.randrange(1, 64)))
            steps.append((t, "serial", data)); t += rnd.randrange(50, 3000)
        steps.append((t + 1000, "serial", op(77, b"\x0f")))
        steps += [(t + 2000 + 300 * k, "edge", 1 + k % 2, "rise" if k % 4 < 2 else "fall") for k in range(8)]
        r = Run(steps, t + 300_000)
        if not r.ok:
            crashes += 1
            if crashes <= 3: bad.append(f"junk run {i}: exit {r.code}, " + next((x for x in r.stderr.splitlines() if "ERROR" in x or "SUMMARY" in x), r.stderr[-200:]))
    if crashes > 3: bad.append(f"... {crashes} junk runs crashed in all")
    return bad


def fingerprint():
    """Outputs over 30 random settings and trigger patterns, independent of the rules' own scenarios."""
    rnd = random.Random(11)
    out = []
    for i in range(30):
        ch = rnd.randrange(1, 5)
        kw = dict(ph1=rnd.randrange(1, 60), ipi=rnd.randrange(1, 60), train=rnd.randrange(20, 900), v1=rnd.randrange(65536),
                  v2=rnd.randrange(65536), biphasic=rnd.randrange(2), ipi_phase=rnd.randrange(0, 20), ph2=rnd.randrange(1, 40),
                  delay=rnd.choice([0, 0, rnd.randrange(50)]), rest=rnd.choice([ZERO, ZERO, rnd.randrange(65536)]),
                  burst=rnd.choice([0, 0, rnd.randrange(20, 200)]), burst_gap=rnd.randrange(0, 100), link1=1, link2=rnd.randrange(2))
        steps = [(0, "serial", train(ch, **kw) + param(128, 1, rnd.randrange(3)) + param(128, 2, rnd.randrange(3)))]
        if rnd.random() < .3:
            n = rnd.randrange(1, 6); ts = sorted(rnd.sample(range(0, 300), n))
            steps.append((1000, "serial", custom(0, ts, [rnd.randrange(65536) for _ in ts]) + param(14, ch, 1) + param(16, ch, rnd.randrange(2))))
        t = 3000
        for _ in range(rnd.randrange(1, 6)):
            k = rnd.random()
            if k < .5: steps.append((t, "edge", rnd.randrange(1, 3), rnd.choice(["rise", "fall"])))
            elif k < .8: steps.append((t, "serial", op(77, bytes([1 << (ch - 1)]))))
            else: steps.append((t, "serial", op(98, bytes([15]))))
            t += rnd.randrange(100, 3000)
        steps.append((t + 500, "serial", op(101) + op(93)))
        r = Run(steps, t + 15_000)
        out.append((r.dac, r.tx, r.ok))
    return hashlib.sha256(repr(out).encode()).hexdigest()


RULES = [r1, r2, r3, r4, r5, r6, r7, r8, r9, r10, r11, r12, r13, r14, r15, r16, r17, r18]

if __name__ == "__main__":
    if sys.argv[1:] == ["fingerprint"]:
        print(fingerprint()); sys.exit()
    pick = [int(x) for x in sys.argv[1:]] or range(1, 19)
    for i in pick:
        try: found = RULES[i - 1]()
        except Exception as e: found = [f"check failed: {type(e).__name__} {e}"]
        print(f"rule {i:2d}: {'ok' if not found else 'BROKEN'}", *found, sep="\n   " if found else " ", flush=True)
