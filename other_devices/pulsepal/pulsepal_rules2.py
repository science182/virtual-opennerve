"""Rules 19-37, frozen in ../PULSEPAL_RULES_EXTENSION.md, checked on the unmodified Pulse Pal 3 firmware.
Same conventions as pulsepal_rules.py: each rule returns a list of problems; empty means it holds."""
import random, struct, sys
import pulsepal_rules as base
from pulsepal_rules import Run, op, param, custom, train, params, near, US, CYC, ZERO

TIMES = ["ph1", "ipi_phase", "ph2", "ipi", "burst", "burst_gap", "train", "delay"]
VOLTS = ["v1", "v2", "rest"]
FLAGS = ["biphasic", "custom", "target", "loop"]
CODE = dict(biphasic=1, v1=2, v2=3, ph1=4, ipi_phase=5, ph2=6, ipi=7, burst=8, burst_gap=9, train=10, delay=11, custom=14, target=15, loop=16, rest=17)
DEFAULT = dict(ph1=[10] * 4, ipi_phase=[10] * 4, ph2=[10] * 4, ipi=[100] * 4, burst=[0] * 4, burst_gap=[0] * 4, train=[100000] * 4, delay=[0] * 4,
               v1=[49152] * 4, v2=[16384] * 4, rest=[ZERO] * 4, biphasic=[0] * 4, custom=[0] * 4, target=[0] * 4, loop=[0] * 4,
               link1=[0] * 4, link2=[0] * 4, modes=[0, 0], cont=[0] * 4)
DISTINCT = dict(ph1=[11, 12, 13, 14], ipi_phase=[1, 2, 3, 4], ph2=[21, 22, 23, 24], ipi=[31, 32, 33, 34], burst=[0, 0, 170, 180], burst_gap=[41, 42, 43, 44],
                train=[501, 602, 703, 804], delay=[5, 16, 27, 38], v1=[50001, 51002, 52003, 53004], v2=[10001, 11002, 12003, 13004], rest=[ZERO, 33001, 32002, 31003],
                biphasic=[1, 0, 1, 0], custom=[0, 0, 3, 4], target=[0, 1, 0, 0], loop=[0, 1, 1, 0], link1=[1, 1, 1, 1], link2=[0, 1, 0, 1], modes=[0, 1], cont=[0] * 4)


def mk(**kw): return {k: list(v) for k, v in {**DEFAULT, **kw}.items()}
def ser(t, d): return (t, "serial", d)
def rise(t, line=1): return [(t, "edge", line, "rise"), (t + 100, "edge", line, "fall")]


def pack(p, names, fmt): return b"".join(struct.pack(f"<4{fmt}", *p[n]) for n in names)
def op92(p): return op(92, pack(p, TIMES, "I") + pack(p, VOLTS, "H") + pack(p, FLAGS + ["cont", "link1", "link2"], "B") + bytes(p["modes"]))
def op73(p):
    b = b"".join(struct.pack("<8I", *[p[n][c] for n in TIMES]) for c in range(4)) + b"".join(struct.pack("<3H", *[p[n][c] for n in VOLTS]) for c in range(4))
    return op(73, b + bytes(p[n][c] for c in range(4) for n in FLAGS) + bytes(p["link1"] + p["link2"] + p["modes"]))
def op74s(p):
    out = [param(CODE[n], c + 1, p[n][c]) for c in range(4) for n in FLAGS[:1] + TIMES + VOLTS + FLAGS[1:]]
    return out + [param(12 + k, c + 1, p[f"link{k + 1}"][c]) for k in range(2) for c in range(4)] + [param(128, k + 1, p["modes"][k]) for k in range(2)]
def op91s(p):
    f = lambda n: "I" if n in TIMES else "H" if n in VOLTS else "B"
    out = [op(91, bytes([CODE[n]]) + pack(p, [n], f(n))) for n in FLAGS[:1] + TIMES + VOLTS + FLAGS[1:]]
    return out + [op(91, bytes([12]) + bytes(p["link1"])), op(91, bytes([13]) + bytes(p["link2"])), op(91, bytes([128]) + bytes(p["modes"]))]
WAYS = {"73": lambda p: [op73(p)], "74": op74s, "91": op91s, "92": lambda p: [op92(p)]}


def readback(p): return pack(p, TIMES, "I") + pack(p, VOLTS, "H") + pack(p, FLAGS + ["link1", "link2"], "B") + bytes(p["modes"])
def filebytes(p):
    b = b""
    for c in range(4):
        b += struct.pack("<8I", *[p[n][c] for n in TIMES]) + bytes([p["biphasic"][c]]) + struct.pack("<3H", *[p[n][c] for n in VOLTS]) + bytes(p[n][c] for n in FLAGS[1:])
    return b + b"".join(bytes([p["modes"][k]] + p[f"link{k + 1}"]) for k in range(2))
def between(r, a, b):
    """Reply bytes sent from a to b (us)."""
    return b"".join(x for t, x in r.tx if a * US <= t < b * US)
def after(r, a, b=10**9): return [(t, c, v) for t, c, v in r.dac if a * US <= t < b * US]
def shape(r, ch, a=0, b=10**9):
    """The channel's changes from a to b us, in cycles from the first: [(cycle, code)]."""
    ev = [(t, v) for t, c, v in after(r, a, b) if c == ch]
    return [(round((t - ev[0][0]) / CYC), v) for t, v in ev]
def crash(r): return [] if r.ok else [f"exit {r.code}: {r.stderr[-150:]}"]


def r19():
    bad, seen = [], {}
    sets = [DISTINCT, mk(ph1=[7, 8, 9, 10], v1=[60000, 5000, 40000, 45000], custom=[1, 2, 0, 0], link1=[1, 1, 1, 1], burst=[0, 0, 60, 0], burst_gap=[0, 0, 25, 0], train=[400] * 4)]
    for i, p in enumerate(sets):
        for how, f in WAYS.items():
            cmds = f(p)
            st = [ser(1000 * k, custom(k, [0, 40 + k], [41000 + k, 46000 + k])) for k in range(4)]
            st += [ser(5000 + 200 * k, d) for k, d in enumerate(cmds)] + [ser(30_000, op(93))] + rise(35_000) + rise(60_000, 2) + [ser(75_000, op(80))]
            r = Run(st, 90_000); bad += crash(r)
            ack = between(r, 5000, 30_000)
            if ack != b"\x01" * len(cmds): bad.append(f"set {i} op {how}: replies {ack.hex()}")
            if between(r, 30_000, 35_000) != readback(p): bad.append(f"set {i} op {how}: op 93 reads back differently")
            seen[i, how] = [(round(t / CYC), c, v) for t, c, v in after(r, 35_000)]
            if len(seen[i, how]) < 20: bad.append(f"set {i} op {how}: only {len(seen[i, how])} output changes")
            if seen[i, how] != seen[i, "73"]: bad.append(f"set {i}: op {how} plays differently from op 73")
    return bad


def r20():
    bad = []
    def go(name, cmd, want, wait=2000):
        r = Run([ser(0, op92(mk(ph1=[20] * 4))), ser(2000, cmd), ser(2000 + wait, op(93)), ser(5000 + wait, op(94))], 10_000 + wait); bad.extend(crash(r))
        if between(r, 2000, 2000 + wait) != b"\x00": bad.append(f"{name}: replied {between(r, 2000, 2000 + wait).hex()}")
        got = between(r, 2000 + wait, 5000 + wait)
        if want is not None and got != readback(want): bad.append(f"{name}: op 93 afterwards is not as documented")
        if len(got) != 178 or len(between(r, 5000 + wait, 10_000 + wait)) != 10: bad.append(f"{name}: later commands did not work")
    for how, f in (("73", op73), ("92", op92)):
        for n in ("ph1", "ph2", "ipi"):
            for c in range(4):
                v = [30 + c, 31, 32, 33]; z = v[:]; z[c] = 0; o = v[:]; o[c] = 1
                go(f"op {how} {n}{c + 1}=0", f(mk(**{n: z})), mk(**{n: o}))
        p = mk(biphasic=[1] * 4, ipi=[0] * 4); r = Run([ser(0, f(p)), ser(2000, op(93))], 5000)
        if between(r, 0, 2000) != b"\x01" or between(r, 2000, 5000) != readback(p): bad.append(f"op {how}: biphasic with no inter-pulse interval refused")
        for n, v in (("custom", 5), ("biphasic", 2), ("target", 2), ("loop", 2)):
            for c in range(4): x = [0] * 4; x[c] = v; go(f"op {how} {n}{c + 1}={v}", f(mk(**{n: x})), None)
        for k in range(2): m = [0, 0]; m[k] = 4; go(f"op {how} mode{k + 1}=4", f(mk(modes=m)), None)
    keep = mk(ph1=[20] * 4)
    for n in ("ph1", "ph2", "ipi"):
        for c in range(4):
            z = [30, 31, 32, 33]; z[c] = 0; o = z[:]; o[c] = 1
            go(f"op 91 {n}{c + 1}=0", op(91, bytes([CODE[n]]) + struct.pack("<4I", *z)), {**keep, n: o})
    for n, v in (("custom", 5), ("biphasic", 2), ("target", 2), ("loop", 2)):
        for c in range(4): x = [0] * 4; x[c] = v; go(f"op 91 {n}{c + 1}={v}", op(91, bytes([CODE[n]]) + bytes(x)), None)
    for k in range(2): m = [0, 0]; m[k] = 4; go(f"op 91 mode{k + 1}=4", op(91, b"\x80" + bytes(m)), None)
    for code in (0, 19, 127, 129): go(f"op 91 code {code}", op(91, bytes([code, 1, 2, 3, 4, 5])), keep, 200_000)
    return bad


def r21():
    bad = []
    p = mk(ph1=[3, 4, 5, 6], ipi=[7, 8, 9, 10], ph2=[2, 3, 4, 5], ipi_phase=[1, 2, 3, 4], delay=[2, 3, 4, 5], train=[60, 70, 80, 90], burst=[0, 0, 40, 0], burst_gap=[0, 0, 11, 0],
           biphasic=[1, 0, 0, 1], custom=[0, 1, 0, 0], link1=[1] * 4)
    x5 = {**p, **{n: [5 * v for v in p[n]] for n in TIMES}}
    seen = {}
    for how, f in WAYS.items():
        for unit, q in ((72, p), (103, x5)):
            t = [0, 6] if unit == 72 else [0, 30]
            st = [ser(0, op(unit)), ser(500, op(94)), ser(1000, custom(0, t, [45000, 47000]))] + [ser(2000 + 200 * k, d) for k, d in enumerate(f(q))]
            r = Run(st + [ser(20_000, op(93))] + rise(25_000), 50_000); bad += crash(r)
            info = between(r, 500, 1000)
            if len(info) != 10 or struct.unpack("<I", info[1:5])[0] != (50 if unit == 72 else 10): bad.append(f"after op {unit}, op 94 sends {info.hex()}")
            if between(r, 20_000, 25_000) != readback(q): bad.append(f"op {how} after op {unit}: op 93 reads back differently")
            seen[how, unit] = [(round(a / CYC), c, v) for a, c, v in after(r, 25_000)]
        if not seen[how, 72] or seen[how, 72] != seen[how, 103]: bad.append(f"op {how}: a set in 50 us units plays differently from five times it in cycles")
    r = Run([ser(0, op92(mk(ph1=[7, 8, 12, 13], train=[2**32 - 1, 100, 103, 104]))), ser(2000, op(72)), ser(3000, op(93)), ser(4000, param(10, 1, 2**32 - 1)), ser(5000, op(103)), ser(6000, op(93)),
             ser(7000, op(81)), ser(20_000, op(94))], 25_000)
    q = params_of(between(r, 3000, 4000))
    if q and (q["ph1"] != (1, 2, 2, 3) or q["train"] != (858993459, 20, 21, 21)): bad.append(f"op 93 in 50 us units: {q['ph1']}, {q['train']}")
    q = params_of(between(r, 6000, 7000))
    if q and q["train"][0] != 2**32 - 1: bad.append(f"a time too long for the timer is held at {q['train'][0]}")
    if between(r, 20_000, 25_000)[1:5] != struct.pack("<I", 50): bad.append("op 81 does not go back to 50 us")
    if between(r, 5000, 6000) != b"\x4b" + struct.pack("<I", 22) or between(r, 2000, 3000) != b"\x4b" + struct.pack("<I", 22): bad.append("a handshake's reply is wrong")
    a = Run([ser(0, op(72)), ser(500, op(75, struct.pack("<I2I2H", 2, 0, 6, 45000, 47000))), ser(2000, param(14, 1, 1) + param(4, 1, 4)), ser(4000, op(77, b"\x01"))], 10_000)
    if shape(a, 1, 4000) != [(0, 45000), (20, ZERO), (30, 47000), (50, ZERO)]: bad.append(f"op 75 in 50 us units plays {shape(a, 1, 4000)}")
    return bad


def params_of(b):
    class R: tx = [(0, b)]
    return params(R) if len(b) == 178 else None


def r22():
    bad = []
    for ch in range(6):
        r = Run([ser(0, op(79, bytes([ch]) + struct.pack("<H", 41000 + ch))), ser(2000, op(94))], 5000); bad += crash(r)
        ok = 1 <= ch <= 4
        if between(r, 0, 2000) != bytes([ok]): bad.append(f"op 79 channel {ch}: replied {between(r, 0, 2000).hex()}")
        got = [r.level(c, 5000 * US) for c in range(1, 5)]
        if got != [41000 + ch if c == ch else ZERO for c in range(1, 5)]: bad.append(f"op 79 channel {ch}: outputs {got}")
        if len(between(r, 2000, 5000)) != 10: bad.append(f"op 79 channel {ch}: next command failed")
    return bad


def r23():
    bad = []
    for ch in range(1, 5):
        r = Run([ser(0, train(ch, ph1=10, ipi=10, train=100, v1=50000)), ser(2000, op(82, bytes([ch, 1]))), ser(3000, op(77, bytes([1 << (ch - 1)]))), ser(20_000, op(98, bytes([1 << (ch - 1)]))),
                 ser(25_000, op(82, bytes([ch, 0]))), ser(26_000, op(77, bytes([1 << (ch - 1)])))], 40_000); bad += crash(r)
        n = len([1 for t, c, v in after(r, 3000, 20_000) if c == ch and v == 50000])
        if n < 80: bad.append(f"continuous channel {ch}: {n} pulses in 17 ms")
        if after(r, 20_300, 26_000): bad.append(f"continuous channel {ch}: still changing after op 98")
        if len([1 for t, c, v in after(r, 26_000) if v == 50000]) != 5: bad.append(f"channel {ch}: continuous mode did not switch off")
        if between(r, 2000, 3000) + between(r, 25_000, 26_000) != b"\x01\x01": bad.append(f"op 82 channel {ch}: replies {between(r, 2000, 3000).hex()}")
    for a, s in ((0, 1), (5, 1), (1, 2)):
        r = Run([ser(0, op(82, bytes([a, s]))), ser(1000, op(94)), ser(2000, train(1, train=100, ph1=10, ipi=10)), ser(4000, op(77, b"\x01"))], 20_000)
        if between(r, 0, 1000) != b"\x00" or len(between(r, 1000, 2000)) != 10: bad.append(f"op 82 channel {a} state {s}: replied {between(r, 0, 1000).hex()}")
        if after(r, 6000): bad.append(f"refused op 82 channel {a} state {s} switched the mode on")
    r = Run([ser(0, custom(0, [0, 20], [45000, 46000])), ser(1000, train(1, custom=1, ph1=10)), ser(2000, op(82, b"\x01\x01")), ser(3000, op(77, b"\x01"))], 20_000)
    if shape(r, 1, 3000) != [(0, 45000), (10, ZERO), (20, 46000), (30, ZERO)]: bad.append(f"custom train in continuous mode plays {shape(r, 1, 3000)[:6]}")
    return bad


def f90(what, name): return op(90, bytes([what, len(name)]) + name)


def r24():
    bad = []
    A, B = {**mk(**DISTINCT), "modes": [2, 1]}, mk(ph1=[3] * 4, v1=[1, 2, 3, 4], link2=[1, 0, 1, 0])
    st = [op92(A), f90(1, b"A.pps"), op(85), op92(B), f90(1, b"LONGNAME.pps"), op(85), f90(2, b"A.pps"), op(93), op(85), f90(2, b"LONGNAME.pps"), op(93),
          f90(2, b"NONE.pps"), op(93), f90(3, b"NONE.pps"), f90(0, b"A.pps"), f90(4, b"A.pps"), op(93), f90(3, b"LONGNAME.pps"), op(85), f90(2, b"LONGNAME.pps"), op(93), f90(3, b"A.pps"), f90(2, b"A.pps"), op(94)]
    b1, b0 = b"\x01", b"\x00"
    want = [b1, b1, filebytes(A), b1, b1, filebytes(B), b1, readback(A), filebytes(A), b1, readback(B), b0, readback(B), b0, b0, b0, readback(B), b1, filebytes(DEFAULT), b0, readback(B), b1, b0, None]
    G = 6000
    r = Run([ser(G * i, d) for i, d in enumerate(st)], G * len(st)); bad += crash(r)
    for i, w in enumerate(want):
        got = between(r, G * i, G * (i + 1))
        if w is None:
            if len(got) != 10: bad.append("the command after the file operations failed")
        elif got != w: bad.append(f"file step {i} (op {st[i][1]}): {got[:12].hex()}... ({len(got)} bytes), expected {w[:12].hex()}... ({len(w)})")
    r = Run([ser(0, op92(mk(ph1=[10] * 4, ipi=[10] * 4, train=[100] * 4))), ser(1000, f90(1, b"A.pps")), ser(7000, op(82, b"\x02\x01")), ser(8000, f90(2, b"A.pps")), ser(14_000, op(77, b"\x03"))], 30_000)
    if len(after(r, 28_000)) == 0 or any(c == 1 for _, c, _ in after(r, 17_000)): bad.append("loading a file changed a channel's continuous loop mode")
    r = Run([ser(0, op92(mk(ph1=[10, 15, 20, 25]))), ser(1000, op(72)), ser(1500, f90(1, b"U.pps")), ser(8000, op(85))], 12_000)
    got = between(r, 8000, 12_000)
    if len(got) != 178 or [struct.unpack("<I", got[42 * c:42 * c + 4])[0] for c in range(4)] != [2, 3, 4, 5]: bad.append("op 85 in 50 us units is wrong")
    return bad


def r25():
    bad = []
    for ch in range(5):
        r = Run([ser(0, op(96, bytes([ch]) + struct.pack("<h", 10))), ser(30_000, op(94))], 40_000); bad += crash(r)
        if between(r, 0, 30_000) != bytes([ch < 4]) or len(between(r, 30_000, 40_000)) != 10: bad.append(f"op 96 channel {ch}: replied {between(r, 0, 30_000).hex()}")
    return bad


def r26():
    P = mk(ph1=[33] * 4)
    st = [(0, op92(P)), (1000, f90(1, b"A.pps")), (7000, op(97, b"WIPX")), (10_000, f90(2, b"A.pps")), (16_000, op(97, b"WIPE")), (116_000, op(93)), (118_000, f90(2, b"A.pps")), (125_000, op(94))]
    r = Run([ser(t, d) for t, d in st], 130_000); bad = crash(r)
    if between(r, 7000, 10_000): bad.append("op 97 with a wrong key sent something")
    if between(r, 10_000, 16_000) != b"\x01": bad.append("op 97 with a wrong key: the saved file does not load")
    x = between(r, 16_000, 116_000)
    if x[-1:] != b"\x01" or x[-3:-1] != b"\r\n" or b"!" not in x[:-3].split(b"\n")[-1] or not all(c in b"\r\n" or 32 <= c < 127 for c in x[:-1]): bad.append(f"op 97 WIPE sent {x!r}")
    if between(r, 116_000, 118_000) != readback(DEFAULT): bad.append("after a format, the parameters are not the defaults")
    if between(r, 118_000, 125_000) != b"\x00": bad.append("a file survived the format")
    if len(between(r, 125_000, 130_000)) != 10: bad.append("the command after the format failed")
    return bad


def r27():
    bad = []
    for s, t in ((0, 1), (1, 1), (0, 65535), (1, 256), (1, 1800), (2, 5), (1, 0), (0, 0)):
        r = Run([ser(0, op(99, bytes([s]) + struct.pack("<H", t))), ser(30_000, op(94))], 40_000); bad += crash(r)
        if between(r, 0, 30_000) != bytes([s < 2 and t > 0]) or len(between(r, 30_000, 40_000)) != 10: bad.append(f"op 99 state {s}, {t} s: replied {between(r, 0, 30_000).hex()}")
    return bad


def r28():
    r = Run([ser(0, op(100)), ser(1000, op(102)), ser(2000, op(87, b"\x24")), ser(3000, op(104, b"\x00")), ser(4000, op(94))], 6000); bad = crash(r)
    if between(r, 0, 1000) != b"\x00": bad.append(f"op 100 sent {between(r, 0, 1000).hex()}")
    if between(r, 1000, 2000) != b"\x0820345420": bad.append(f"op 102 sent {between(r, 1000, 2000)!r}")
    if between(r, 2000, 3000) != b"\x01": bad.append(f"op 87 on a high pin sent {between(r, 2000, 3000).hex()}")
    if between(r, 3000, 4000) != b"\x00": bad.append(f"op 104 with 0 sent {between(r, 3000, 4000).hex()}")
    if len(between(r, 4000, 6000)) != 10: bad.append("the next command failed")
    return bad


def r29():
    r = Run([ser(0, op(78, b"\x09Hey\xfethere")), ser(30_000, op(89, b"Client")), ser(60_000, train(1, train=100000) + op(77, b"\x01")), ser(70_000, op(81)), ser(120_000, op(94))], 130_000); bad = crash(r)
    show = lambda a, b: [x for t, x in r.screen if a * US <= t < b * US]
    has = lambda xs, *w: any([p.strip() for p in x.split("|")][:len(w)] == list(w) for x in xs)
    if not has(show(0, 30_000), "Hey", "there"): bad.append(f"op 78: screen {show(0, 30_000)}")
    if not any("Client Connected" in x for x in show(30_000, 60_000)): bad.append(f"op 89: screen {show(30_000, 60_000)}")
    if not any("PULSE PAL" in x for x in show(70_000, 120_000)[-1:]): bad.append(f"op 81: screen {show(70_000, 120_000)}")
    if after(r, 70_300) or r.level(1, 71_000 * US) != ZERO: bad.append("op 81 did not stop the channel")
    if len(between(r, 120_000, 130_000)) != 10: bad.append("the next command failed")
    return bad


def r30():
    bad = []
    body = lambda k: struct.pack("<I3I3H", 3, 0, 30 + 10 * k, 90 + 10 * k, 40000 + k, 41000 + k, 42000 + k)
    want = lambda k: [(0, 40000 + k), (10, ZERO), (30 + 10 * k, 41000 + k), (40 + 10 * k, ZERO), (90 + 10 * k, 42000 + k), (100 + 10 * k, ZERO)]
    for how in ("legacy", "95"):
        load = [op(75, body(0)), op(76, body(1))] if how == "legacy" else [op(95, b"\x00" + body(0)), op(95, b"\x01" + body(1))]
        load += [op(95, b"\x02" + body(2)), op(95, b"\x03" + body(3)), op(95, b"\x04" + body(4))]
        for shift in range(4):
            r = Run([ser(1000 * k, d) for k, d in enumerate(load)] + [ser(6000, b"".join(train(c + 1, custom=(c + shift) % 4 + 1, ph1=10) for c in range(4))), ser(9000, op(94)), ser(10_000, op(77, b"\x0f"))], 20_000)
            bad += crash(r)
            if between(r, 0, 5000) != b"\x01\x01\x01\x01\x00" or between(r, 9000, 10_000)[:1] != b"\x03": bad.append(f"{how}: load replies {between(r, 0, 5000).hex()}")
            for c in range(4):
                if shape(r, c + 1, 10_000) != want((c + shift) % 4): bad.append(f"{how}: channel {c + 1}, train {(c + shift) % 4 + 1} plays {shape(r, c + 1, 10_000)}")
    return bad


def r31():
    def go(times, volts, end=20_000, **kw):
        r = Run([ser(0, custom(0, times, volts)), ser(1000, train(1, custom=1, target=1, ph1=10, ipi=10, burst=50, **kw)), ser(3000, op(77, b"\x01"))], end)
        return [(t, v) for t, v in shape(r, 1, 3000) if v != ZERO], shape(r, 1, 3000)
    # pulses at 0, 20, 40 of each 50-cycle burst (the third ends exactly with the burst)
    burst = lambda t, v, off=(0, 20, 40): [(t + o, v) for o in off]
    bad = []
    on, _ = go([0, 100, 200], [45000, 46000, 47000], train=30)
    alt = [(t + o, v) for t, v in ((0, 45000), (100, 46000), (200, 47000)) for o in (0, 20)]
    if on != burst(0, 45000) + burst(100, 46000) + burst(200, 47000) and on != alt: bad.append(f"custom bursts: {on}")
    k = (0, 20, 40) if on != alt else (0, 20)
    on, _ = go([0, 30, 100], [45000, 46000, 47000], train=30)
    if on != burst(0, 45000, k) + burst(100, 47000, k): bad.append(f"a burst during the one before: {on}")
    on, _ = go([0, 80], [45000, 46000], train=300, loop=1)
    want = [x for s in (0, 130, 260) for x in burst(s, 45000, k) + burst(s + 80, 46000, k) if x[0] < 300]
    if on != want: bad.append(f"looping custom bursts: {on}, expected {want}")
    r = Run([ser(0, custom(0, [0, 100], [45000, 50000])), ser(1000, train(1, biphasic=1, custom=1, target=1, ph1=5, ipi_phase=3, ph2=6, ipi=6, burst=40)), ser(3000, op(77, b"\x01"))], 20_000)
    want = [(s + o, v) for s, a in ((0, 45000), (100, 50000)) for i in (0, 20) for o, v in ((i, a), (i + 5, ZERO), (i + 8, 65536 - a), (i + 14, ZERO))]
    if shape(r, 1, 3000) != want: bad.append(f"biphasic custom bursts: {shape(r, 1, 3000)}")
    return bad


def r32():
    bad = []
    for ph1, times, want in ((10, [0, 10, 18, 40], [(0, 45000), (10, 46000), (18, 47000), (28, ZERO), (40, 48000), (50, ZERO)]),
                             (10, [5, 15, 26], [(0, 45000), (10, 46000), (20, ZERO), (21, 47000), (31, ZERO)])):
        r = Run([ser(0, custom(0, times, [45000, 46000, 47000, 48000][:len(times)])), ser(1000, train(1, custom=1, ph1=ph1)), ser(3000, op(77, b"\x01"))], 10_000)
        if shape(r, 1, 3000) != want: bad.append(f"waveform at {times}: {shape(r, 1, 3000)}")
    return bad


def r33():
    bad = []
    for line in (1, 2):
        other = 3 - line; sync = [0, 0]; sync[line - 1] = 3
        play = lambda **kw: mk(ph1=[10] * 4, ipi=[10] * 4, train=[30] * 4, modes=sync, **kw)
        def code(r, a, b): return sorted({v for _, c, v in after(r, a, b) if c == 1 and v != ZERO})
        r = Run([ser(0, op92(play(v1=[50000] * 4))), ser(1000, op92(play(v1=[51000] * 4))), ser(2000, op92(play(v1=[52000] * 4))), ser(3000, op(77, b"\x01"))] + rise(5000, line) + [ser(7000, op(77, b"\x01")),
                 ser(9000, param(2, 1, 53000)), ser(10_000, op(77, b"\x01"))] + rise(12_000, line) + [ser(14_000, op(77, b"\x01")), ser(16_000, op(91, b"\x02" + struct.pack("<4H", *[54000] * 4))), ser(17_000, op(77, b"\x01"))], 20_000)
        bad += crash(r)
        got = [code(r, a, b) for a, b in ((3000, 5000), (7000, 9000), (10_000, 12_000), (14_000, 16_000), (17_000, 20_000))]
        if got != [[50000], [52000], [53000], [53000], [54000]]: bad.append(f"sync on channel {line}: voltages played {got}")
        for k in range(4):
            r = Run([ser(0, custom(k, [0, 20], [40000, 41000])), ser(1000, op92(play(custom=[k + 1] * 4))), ser(2000, custom(k, [0, 30], [42000, 43000])), ser(3000, op(77, b"\x01"))] + rise(6000, line) + [ser(8000, op(77, b"\x01"))], 12_000)
            a, b = shape(r, 1, 3000, 6000), shape(r, 1, 8000)
            if a != [(0, 40000), (10, ZERO), (20, 41000), (30, ZERO)] or b != [(0, 42000), (10, ZERO), (30, 43000), (40, ZERO)]: bad.append(f"sync on {line}, train {k + 1}: before the edge {a}, after {b}")
        r = Run([ser(0, op92(play(v1=[50000] * 4))), ser(1000, op92(play(v1=[51000] * 4))), ser(2000, param(128, line, 0)), ser(3000, param(128, line, 3))] + rise(5000, line) + [ser(7000, op(77, b"\x01"))], 10_000)
        if code(r, 7000, 10_000) != [50000]: bad.append(f"sync on {line}: a set stored before leaving the mode was loaded, {code(r, 7000, 10_000)}")
    return bad


def r34():
    bad = []
    q = mk(ph1=[77] * 4, rest=[40000] * 4, link1=[1] * 4)
    for name, cut in (("73", op73(q)[:60]), ("91", op(91, b"\x11\x05\x05\x05")), ("92", op92(q)[:150])):
        st = [ser(0, op92(mk(link1=[1] * 4, ph1=[20] * 4, rest=[33000, ZERO, ZERO, ZERO]))), ser(1000, op(101)), ser(2000, cut)] + rise(300_000) + [ser(310_000, op(77, b"\x0f")), (500_000, "click"),
              ser(3_500_000, op(93)), ser(3_502_000, op(101)), ser(3_504_000, op(77, b"\x01"))]
        r = Run(st, 3_520_000); bad += crash(r)
        if between(r, 2000, 500_000) != b"\x00": bad.append(f"op {name} cut short: replied {between(r, 2000, 500_000).hex()}")
        if not any("COMM" in x for t, x in r.screen if t > 2000 * US): bad.append(f"op {name} cut short: no comm failure on the screen")
        if [r.level(c, 290_000 * US) for c in range(1, 5)] != [33000, ZERO, ZERO, ZERO]: bad.append(f"op {name} cut short: outputs {[r.level(c, 290_000 * US) for c in range(1, 5)]}")
        if after(r, 290_000, 499_000): bad.append(f"op {name} cut short: a trigger played during the comm failure")
        if between(r, 3_500_000, 3_502_000) != readback(DEFAULT): bad.append(f"op {name} cut short: not the default parameters after the click")
        s = between(r, 3_502_000, 3_504_000)
        if len(s) != 29 or struct.unpack("<I", s[25:])[0] != 1: bad.append(f"op {name} cut short: status {s.hex()}")
        if len(after(r, 3_504_000)) < 10: bad.append(f"op {name} cut short: no playback after the click")
    return bad


def r35():
    r = Run([ser(0, op(93)), ser(1000, op(85))], 5000); bad = crash(r)
    if between(r, 0, 1000) != readback(DEFAULT): bad.append(f"op 93 at startup: {params_of(between(r, 0, 1000))}")
    if between(r, 1000, 5000) != filebytes(DEFAULT): bad.append("op 85 at startup is not the default file")
    return bad


def r36():
    bad = []
    for bits in range(16):
        r = Run([ser(0, op92(mk(train=[1000] * 4))), ser(1000, op(77, bytes([bits]))), ser(3000, op(101)), ser(4000, op(80)), ser(5000, op(77, b"\x0f")), ser(7000, op(98, bytes([bits]))), ser(8000, op(101))], 10_000); bad += crash(r)
        first = {c: min(t for t, k, v in after(r, 1000, 4000) if k == c) for c in {k for _, k, _ in after(r, 1000, 4000)}}
        on = [c for c in range(1, 5) if bits >> (c - 1) & 1]
        if sorted(first) != on or len({round(t / CYC) for t in first.values()}) > 1: bad.append(f"op 77 bits {bits:04b}: started {first}")
        s, s2 = between(r, 3000, 4000), between(r, 8000, 10_000)
        if len(s) != 29 or s[0] != bits or struct.unpack("<4I", s[9:25]) != tuple(int(c in on) for c in range(1, 5)): bad.append(f"op 77 bits {bits:04b}: status {s.hex()}")
        if len(s2) != 29 or s2[0] != 15 - bits or {c for _, c, _ in after(r, 7300)} != {c for c in range(1, 5) if c not in on}: bad.append(f"op 98 bits {bits:04b}: status {s2.hex()}")
    for line in (1, 2):
        for c in range(4):
            x = [0] * 4; x[c] = 1
            r = Run([ser(0, op92(mk(train=[200] * 4, **{f"link{line}": x})))] + rise(2000, 1) + rise(6000, 2) + [ser(9000, op(101))], 12_000)
            t0 = 2000 if line == 1 else 6000
            if {k for _, k, _ in after(r, 1000)} != {c + 1} or {k for _, k, _ in after(r, t0, t0 + 1000)} != {c + 1}: bad.append(f"link {line} to output {c + 1} plays on {({k for _, k, _ in after(r, 1000)})}")
            s = between(r, 9000, 12_000)
            if len(s) == 29 and struct.unpack("<6I", s[1:25]) != (1, 1, *x): bad.append(f"link {line} to output {c + 1}: counts {struct.unpack('<6I', s[1:25])}")
    return bad


def r37():
    bad = []
    rnd = random.Random(37)
    for i in range(5):
        k = lambda a, b: [rnd.randrange(a, b) for _ in range(4)]
        p = mk(ph1=k(2, 30), ipi_phase=k(0, 12), ph2=k(2, 30), ipi=k(2, 40), burst=[rnd.choice([0, 90, 130]) for _ in range(4)], burst_gap=k(5, 60), train=k(200, 900), delay=k(0, 40), v1=k(34000, 65000),
               v2=k(0, 30000), biphasic=k(0, 2), custom=[0, 0, 2, 0] if i % 2 else [0, 3, 0, 1], loop=[0, 1, i % 2, 1], link1=[1] * 4)
        load = [ser(300 * j, custom(j, [0, 60 + j, 130 + j], [40000 + j, 45000 + j, 50000 + j])) for j in range(4)]
        def go(links): return Run(load + [ser(2000, op92({**p, "link1": links}))] + rise(4000), 20_000)
        together = go([1] * 4); bad += crash(together)
        for c in range(4):
            x = [0] * 4; x[c] = 1; alone = go(x)
            a, b = ([(round(t / CYC), v) for t, k2, v in after(r, 4000) if k2 == c + 1] for r in (together, alone))
            if a != b or len(a) < 2: bad.append(f"set {i} channel {c + 1}: plays differently when the others play")
    ref = shape(Run([ser(0, train(1, ph1=10, ipi=10, train=200, v1=50000)), ser(2000, op(77, b"\x01"))], 8000), 1, 2000)
    for c in range(1, 5):
        for kw in (dict(burst=60, burst_gap=0), dict(burst=0, burst_gap=60)):
            r = Run([ser(0, train(c, ph1=10, ipi=10, train=200, v1=50000, **kw)), ser(2000, op(77, bytes([1 << (c - 1)])))], 8000)
            if shape(r, c, 2000) != ref: bad.append(f"channel {c}, {kw}: plays {shape(r, c, 2000)[:8]}")
    return bad


RULES = [r19, r20, r21, r22, r23, r24, r25, r26, r27, r28, r29, r30, r31, r32, r33, r34, r35, r36, r37]

if __name__ == "__main__":
    pick = [int(x) for x in sys.argv[1:]] or range(19, 38)
    for i in pick:
        try: found = RULES[i - 19]()
        except Exception as e: found = [f"check failed: {type(e).__name__} {e}"]
        print(f"rule {i:2d}: {'ok' if not found else 'BROKEN'}", *found, sep="\n   " if found else " ", flush=True)
