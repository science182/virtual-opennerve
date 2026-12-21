"""Re-judges the Pulse Pal planted mistakes with a much wider behaviour fingerprint.

The first fingerprint (pulsepal_rules.fingerprint) sends only ops 74, 77, 93, 95, 98 and 101 with valid values. A change in any
other command was therefore called 'no effect' unless a rule happened to catch it. This one sends every host command
except 86 (debug pin write; op 104, the joystick test, gets only its refused value), with valid and out-of-range values, then plays what was programmed.
Written after seeing the list of planted mistakes, so it is not blind; it can only add mistakes the rules missed.
Watches DAC changes, reply bytes, screen text, crashes. Does not watch LEDs.

Two strengths: 'strict' = anything in the log differs; 'loose' = ignores shifts of 20 us or less in when things happen.
Usage: python audit/pulsepal_wide.py"""
import concurrent.futures, csv, os, pathlib, random, shutil, struct, subprocess, sys, tempfile
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "other_devices/pulsepal"))
import pulsepal, plant_pulsepal as plant
from pulsepal_rules import op, param, custom, train, T0, ZERO, BYTE, U16


def settings(rnd, bad=False):
    """One random parameter set, four channels, valid unless bad."""
    r = lambda a, b: [rnd.randrange(a, b) for _ in range(4)]
    p = dict(times=[r(1, 60), r(0, 20), r(1, 40), r(1, 60), [rnd.choice([0, 0, rnd.randrange(20, 200)]) for _ in range(4)], r(0, 100), r(20, 900), r(0, 50)],
             volts=[r(0, 65536), r(0, 65536), [rnd.choice([ZERO, rnd.randrange(65536)]) for _ in range(4)]],
             flags=[r(0, 2), r(0, 3), r(0, 2), r(0, 2)], cont=[0, 0, 0, int(rnd.random() < .3)],
             links=[rnd.randrange(2) for _ in range(8)], modes=[rnd.randrange(3) for _ in range(2)])
    if bad:
        for _ in range(3):
            k = rnd.randrange(8); c = rnd.randrange(4)
            if k == 0: p["times"][0][c] = 0
            elif k == 1: p["times"][2][c] = 0
            elif k == 2: p["times"][3][c] = 0
            elif k == 3: p["modes"][rnd.randrange(2)] = rnd.choice([4, 9])
            else: p["flags"][k - 4][c] = rnd.choice([2, 5, 77]) if k != 5 else rnd.choice([5, 77])
    return p


def op92(p):
    return op(92, b"".join(struct.pack("<4I", *t) for t in p["times"]) + b"".join(struct.pack("<4H", *v) for v in p["volts"])
              + b"".join(bytes(f) for f in p["flags"]) + bytes(p["cont"]) + bytes(p["links"]) + bytes(p["modes"]))


def op73(p):
    b = b"".join(struct.pack("<I", p["times"][k][c]) for c in range(4) for k in range(8))
    b += b"".join(struct.pack("<H", p["volts"][k][c]) for c in range(4) for k in range(3))
    return op(73, b + bytes(p["flags"][k][c] for c in range(4) for k in range(4)) + bytes(p["links"]) + bytes(p["modes"]))


T_CODE, V_CODE, F_CODE = [4, 5, 6, 7, 8, 9, 10, 11], [2, 3, 17], [1, 14, 15, 16]


def op91s(p):
    out = [op(91, bytes([c]) + struct.pack("<4I", *v)) for c, v in zip(T_CODE, p["times"])]
    out += [op(91, bytes([c]) + struct.pack("<4H", *v)) for c, v in zip(V_CODE, p["volts"])]
    out += [op(91, bytes([c]) + bytes(v)) for c, v in zip(F_CODE, p["flags"])]
    return out + [op(91, b"\x0c" + bytes(p["links"][:4])), op(91, b"\x0d" + bytes(p["links"][4:])), op(91, b"\x12" + bytes(p["cont"])), op(91, b"\x80" + bytes(p["modes"]))]


def op74s(p):
    out = [param(c, ch + 1, v[ch]) for ch in range(4) for c, v in zip(T_CODE + V_CODE + F_CODE, p["times"] + p["volts"] + p["flags"])]
    out += [param(12 + k, ch + 1, p["links"][4 * k + ch]) for k in range(2) for ch in range(4)] + [param(18, ch + 1, p["cont"][ch]) for ch in range(4)]
    return out + [param(128, k + 1, p["modes"][k]) for k in range(2)]


class Script:
    def __init__(self): self.t, self.lines = 1000, []
    def send(self, data, wait=300):
        self.lines.append(f"{T0 + self.t} serial {data.hex()}"); self.t += wait; return self
    def edge(self, line, d, wait=300):
        self.lines.append(f"{T0 + self.t} edge {line} {d}"); self.t += wait; return self
    def play(self, rnd):
        """Read back, soft-trigger every channel, then trigger edges, status, stop."""
        self.send(op(93), 1500).send(op(77, b"\x0f"), 14_000).send(op(101), 500)
        for line in (1, 2):
            self.edge(line, "rise", rnd.randrange(500, 4000)).edge(line, "fall", rnd.randrange(500, 9000))
        for ch in range(4): self.send(op(77, bytes([1 << ch])), rnd.randrange(200, 3000))
        return self.send(op(101), 500).send(op(98, bytes([rnd.randrange(16)])), 1000).send(op(80), 1000).send(op(101), 1000)
    def text(self): return f"end {T0 + self.t + 5000}\n{T0} serial {op(103).hex()}\n" + "\n".join(self.lines) + "\n"


def scripts():
    out = {}
    def add(name, s): out[name] = s.text()
    for k in range(5):                                            # every way of programming a whole set, valid and not
        for bad in (False, True):
            for how in ("73", "74", "91", "92"):
                rnd = random.Random(f"{how}{bad}{k}"); p = settings(rnd, bad); s = Script()
                s.send(op(103) if k % 2 == 0 else op(72), 500)
                for i in range(3): s.send(custom(i, sorted(rnd.sample(range(300), 4)), [rnd.randrange(65536) for _ in range(4)]), 800)
                for d in {"73": lambda: [op73(p)], "74": lambda: op74s(p), "91": lambda: op91s(p), "92": lambda: [op92(p)]}[how](): s.send(d)
                add(f"op{how} {'bad' if bad else 'ok'} {k}", s.play(rnd).send(op(93), 1000))
    for k in range(4):                                            # param sync, custom trains stored for the edge
        rnd = random.Random(f"sync{k}"); s = Script(); p = settings(rnd); p["modes"] = [3, 0] if k % 2 else [0, 3]; q = settings(rnd); q["modes"] = [[3, 0], [0, 3], [0, 0], [1, 2]][k]
        s.send(custom(0, [0, 50], [40000, 50000]), 800).send(op92(p), 500).send(op(77, b"\x0f"), 2000).send(op92(q), 500).send(custom(0, [0, 90], [20000, 30000]), 800)
        s.edge(1 + (k + 1) % 2, "rise", 400).edge(1 + (k + 1) % 2, "fall", 15_000)
        if k == 2: s.send(op92(p), 300).send(op92(settings(rnd)), 300).edge(2, "rise", 500).edge(2, "fall", 9000)
        add(f"param sync {k}", s.play(rnd))
    for k in range(3):                                            # settings files: save, change, load, read, delete, bad requests
        rnd = random.Random(f"sd{k}"); s = Script(); name = [b"ONE.pps", b"A.pps", b"LONGNAME.pps"][k]
        f = lambda what, n: op(90, bytes([what, len(n)]) + n)
        s.send(op92(settings(rnd)), 500).send(f(1, name), 5000).send(op(85), 2000).send(op92(settings(rnd)), 500).send(f(1, b"TWO.pps"), 5000)
        s.send(f(2, name), 5000).send(op(93), 1000).send(op(85), 2000).send(f(3, b"TWO.pps"), 3000).send(op(85), 2000).send(f(2, b"TWO.pps"), 3000)
        s.send(f(2, b"NONE.pps"), 3000).send(f(0, name), 3000).send(f(4, name), 3000).send(f(2, b""), 3000).send(op(85), 2000)
        s.send(op(72), 500).send(op(85), 2000).send(f(3, name), 3000).send(op(85), 2000).send(f(2, name), 3000)
        add(f"settings file {k}", s.play(rnd))
    rnd = random.Random("wipe"); s = Script(); f = op(90, b"\x02\x05A.pps")   # format the (simulated) card: wrong key, then right
    s.send(op92(settings(rnd)), 500).send(op(90, b"\x01\x05A.pps"), 5000).send(op(97, b"WIPX"), 2000).send(f, 5000).send(op(97, b"WIPE"), 20_000).send(f, 5000).send(op(93), 1000)
    add("format card", s)
    rnd = random.Random("small"); s = Script()                    # the small commands, each with good and refused values
    for ch in range(6): s.send(op(79, bytes([ch]) + struct.pack("<H", 20000 + 7000 * ch)))
    for ch in range(6): s.send(op(82, bytes([ch, 1]))).send(op(77, b"\x0f"), 1500).send(op(82, bytes([ch, 2]))).send(op(82, bytes([ch, 0])), 1500)
    for ch in range(5): s.send(op(96, bytes([ch]) + struct.pack("<H", 100 + ch)), 1500)
    for a, b in ((1, 5), (0, 5), (1, 0), (2, 5)): s.send(op(99, bytes([a]) + struct.pack("<H", b)), 1500)
    s.send(op(94)).send(op(100)).send(op(101)).send(op(102)).send(op(72)).send(op(94)).send(op(89, b"Client"), 3000)
    s.send(op(78, bytes([9]) + b"Hey" + b"\xfe" + b"there"), 3000).send(op(87, bytes([36])), 1000).send(op(104, b"\x00")).send(op(81), 5000).send(op(93), 1000)
    add("small commands", s)
    for k in range(3):                                            # custom trains: legacy loads, refusals, burst targets, reload while playing
        rnd = random.Random(f"custom{k}"); s = Script()
        body = lambda n: struct.pack("<I", n) + struct.pack(f"<{n}I", *sorted(rnd.sample(range(400), n))) + struct.pack(f"<{n}H", *[rnd.randrange(65536) for _ in range(n)])
        s.send(op(75, body(5)), 1000).send(op(76, body(3)), 1000).send(op(95, b"\x02" + body(6)), 1000).send(op(95, b"\x03" + body(1)), 1000).send(op(95, b"\x04" + body(2)), 1000)
        s.send(op(95, b"\x01" + struct.pack("<I", 0)), 1000)
        for ch in range(1, 5): s.send(train(ch, custom=ch, target=(ch + k) % 2, loop=(ch // 2 + k) % 2, biphasic=(ch + k) % 2, ph1=5, ipi_phase=2, ph2=5, ipi=4, burst=30, burst_gap=11, train=700, link1=1), 1200)
        s.send(op(77, b"\x0f"), 2500).send(op(95, bytes([k]) + body(4)), 6000).send(op(72), 500).send(op(95, b"\x00" + body(4)), 1000)
        add(f"custom trains {k}", s.play(rnd))
    for k, cut in enumerate((op(73, b"\x05" * 60), op(92, b"\x05" * 60), op(91, b"\x02\x05"), op(74, b"\x04\x01\x05"), op(95, b"\x00\x05\x00\x00\x00\x01"))):
        s = Script(); s.send(train(1, ph1=10, ipi=40, train=100000, v1=50000)).send(op(77, b"\x01"), 2000).send(cut, 700_000)     # cut short
        s.lines.append(f"{T0 + s.t} click"); s.t += 2_600_000
        add(f"cut short {k}", s.send(op(93), 1000).send(op(101), 1000).send(op(77, b"\x0f"), 3000))
    for k in range(2):                                            # bursts with one of the two times 0
        for ch in range(1, 5):
            s = Script(); s.send(train(ch, ph1=10, ipi=10, burst=60 * k, burst_gap=60 * (1 - k), train=600, v1=50000), 1500)
            add(f"half burst {k} {ch}", s.send(op(77, b"\x0f"), 9000))
    return out


def behave(exe):
    out = {}
    for name, text in SCRIPTS.items():
        try: r = pulsepal.run(text, exe, timeout=120)
        except subprocess.TimeoutExpired: out[name] = ("hang", [], []); continue
        ev = [x.split(" ", 2) for x in r.stdout.splitlines() if x[0] != "E"]
        out[name] = (r.returncode, [(k, int(t), rest[0] if rest else "") for k, t, *rest in ev])
    return out


def differ(a, b):
    """(strict, loose, first scenarios that differ loosely)"""
    strict, where = a != b, []
    for n in SCRIPTS:
        x, y = a[n], b[n]
        if x[0] != y[0]: where.append(n); continue
        # each output, the reply bytes and the screen are compared as separate streams, so harmless reordering is ignored
        def streams(ev):
            d = {c: [] for c in "1234"}
            for k, t, v in ev:
                if k == "D": d[v.split()[0]].append((t, v))
            return d, "".join(v for k, _, v in ev if k == "S"), [v for k, _, v in ev if k == "L"], [v for k, _, v in ev if k in "XR"]
        (da, *ra), (db, *rb) = streams(x[1]), streams(y[1])
        if ra != rb or any(len(da[c]) != len(db[c]) or any(p[1] != q[1] or abs(p[0] - q[0]) > 20_000 for p, q in zip(da[c], db[c])) for c in "1234"): where.append(n)
    return strict, bool(where), where


SCRIPTS = scripts()

if __name__ == "__main__":
    old = list(csv.DictReader(open(ROOT / "results/pulsepal_planted.csv")))
    every = plant.candidates(pulsepal.FW)
    todo = random.Random(2026).sample(every, 120)
    assert [(m["file"], str(m["line"]), m["kind"], m["new"]) for m in todo] == [(m["file"], m["line"], m["kind"], m["new"]) for m in old], "not the same 120 edits"
    exe = pulsepal.build(); clean = behave(exe)
    again = differ(clean, behave(exe))
    print(f"{len(SCRIPTS)} scenarios; the clean copy run twice differs: strict {again[0]}, loose {again[1]}")
    print("clean copy exit codes:", sorted({str(v[0]) for v in clean.values()}), flush=True)

    def one(m):
        if m["result"] == "does not compile": return {**m}
        with tempfile.TemporaryDirectory(prefix="pp-wide-") as d:
            fw = pathlib.Path(d) / "PulsePal"; shutil.copytree(pulsepal.FW, fw)
            p = fw / m["file"]; lines = p.read_text().split("\n"); i = int(m["line"]) - 1
            assert lines[i] == m["old"]; lines[i] = m["new"]; p.write_text("\n".join(lines))
            s, l, where = differ(clean, behave(pulsepal.build(fw, out=d)))
        return {**m, "wide_strict": "yes" if s else "no", "wide_loose": "yes" if l else "no", "where": "; ".join(where[:4]) + (f" (+{len(where) - 4})" if len(where) > 4 else "")}
    with concurrent.futures.ThreadPoolExecutor(8) as pool: done = list(pool.map(one, old))
    cols = ["file", "line", "kind", "old", "new", "result", "noticed_by", "changes_behaviour", "tools", "wide_strict", "wide_loose", "where"]
    with open(ROOT / "results/pulsepal_wide.csv", "w", newline="") as f:
        w = csv.DictWriter(f, cols, restval=""); w.writeheader(); w.writerows(done)
    ran = [m for m in done if m["result"] != "does not compile"]
    for name in ("wide_loose", "wide_strict"):
        real = [m for m in ran if m["changes_behaviour"] == "yes" or m[name] == "yes"]
        print(f"{name}: {len(real)} of {len(ran)} change behaviour; rules {sum(m['result'] == 'caught' for m in real)}, tools {sum(m['tools'] == 'caught' for m in real)}")
    print("caught by the rules but invisible here:", sum(m["result"] == "caught" and m["wide_strict"] == "no" for m in ran))
    for m in ran:
        if m["result"] == "missed" and (m["wide_strict"] == "yes" or m["changes_behaviour"] == "yes"):
            print(f"missed {m['file']}:{m['line']} {m['kind']} loose={m['wide_loose']} tools={m['tools']} | {m['old'].strip()[:70]} | {m['where']}")
    for m in ran:
        if m["wide_strict"] == "no": print(f"silent {m['result']} {m['file']}:{m['line']} {m['kind']} | {m['old'].strip()[:80]}")
