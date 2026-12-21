"""Second look at the missed changes that reach the output (level 1 in results/missed_reach.csv): how big, and at which settings?

Written AFTER seeing missed_reach.py's result, so exploratory. The two samples draw the electrodes at random, so 1 in 5 settings puts
both sides on the same electrode, which no rule covers. This repeats the samples' first kind (300 settings, seed 3) with two different
electrodes, a fresh device each time or carried over from the setting before, and records the largest difference from the clean copy.
Usage: python audit/missed_size.py"""
import concurrent.futures, csv, os, pathlib, pickle, random, shutil, subprocess, sys, tempfile
import numpy as np
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "audit"), str(ROOT / "firmware_check"), str(ROOT)]
HARD = ("SP02", "SP03", "SP04", "SP05", "SP06", "SP07", "SP08", "SP13")


def look():
    import rules as r
    rnd, out = random.Random(3), []
    s = r.Stimulator()
    for i in range(300):
        s = s if i % 3 else r.Stimulator()
        for key in HARD:
            low, high, _, step = r.VALUES[key]
            high = {"SP04": 100, "SP07": 20, "SP08": 20}.get(key, high)
            s.set(key, low + step * rnd.randrange(round((high - low) / step) + 1))
        a, c = rnd.choice(r.PAIRS); s.set("SP10", a); s.set("SP09", c)
        got = s.run(int(min(2000, 2.4 * s.get("SP04") * (s.get("SP07") + s.get("SP08")))))
        timer = s.timer(); s.stop()
        ohm, ohm2 = rnd.choice((300, 800, 1500, 3000)), rnd.choice((0, 300, 440, 460, 800, 3000))
        out.append((got, timer, s.impedance(ohm), s.therapy_starts_after_impedance_test(ohm2), s.get("SP13"), s.get("SP03")))
    return out


def ask(root):
    with tempfile.TemporaryDirectory() as t:
        subprocess.run([sys.executable, __file__, "look", t + "/x"], check=True, timeout=600, env={**os.environ, "OPENNERVE_FW": str(root)})
        return pickle.load(open(t + "/x", "rb"))


def size(a, b):
    """Largest differences over all settings: wrong electrode half-cycles, strength (mV), pulse timing (us), impedance (%), and counts."""
    d = dict(refused=0, electrode_rows=0, strength_mV=0.0, timing_us=0.0, impedance_pct=0.0, may_start=0, limit_mA=0.0)
    for (g, t, z, ok, lim, w), (g2, t2, z2, ok2, lim2, w2) in zip(a, b):
        if (g is None) != (g2 is None): d["refused"] += 1
        elif g is not None:
            d["electrode_rows"] += int((g[:, :, 1:6] != g2[:, :, 1:6]).any(axis=2).sum())
            d["strength_mV"] = max(d["strength_mV"], float(abs(g[:, :, 6] - g2[:, :, 6]).max()))
        d["timing_us"] = max([d["timing_us"], abs(w - w2)] + [abs(x - y) for x, y in zip(t, t2)])
        d["impedance_pct"] = max(d["impedance_pct"], 100 * abs(z2 - z) / z if z else 0)
        d["may_start"] += ok != ok2; d["limit_mA"] = max(d["limit_mA"], abs(lim - lim2))
    return {k: round(v, 2) for k, v in d.items()}


if __name__ == "__main__":
    if sys.argv[1:2] == ["look"]: pickle.dump(look(), open(sys.argv[2], "wb")); sys.exit()
    import fixes, plant, stronger_tools as st
    ids = {(r["set"], r["id"]) for r in csv.DictReader(open(ROOT / "results/missed_reach.csv")) if r["level"] == "1"}
    with tempfile.TemporaryDirectory(prefix="size-") as d:
        st.CLEAN = {f"fixes 1-{n}": fixes.make_copy(f"{d}/{n}", [k for k in fixes.FIXES if k <= n]) for n in (7, 8)}
        base = {c: ask(p) for c, p in st.CLEAN.items()}
        for c, p in st.CLEAN.items(): assert not any(size(base[c], ask(p)).values()), "not repeatable"

        def one(m):
            copy = st.COPY[m["set"].split()[1]]
            with tempfile.TemporaryDirectory(prefix="size-") as t:
                shutil.copytree(st.CLEAN[copy], t, dirs_exist_ok=True); st.edit(pathlib.Path(t) / plant.FW_DIR / m["file"], m["edits"])
                return {**m, **size(base[copy], ask(t))}
        with concurrent.futures.ThreadPoolExecutor(6) as pool: done = list(pool.map(one, [m for m in st.load() if (m["set"], m.get("id")) in ids]))
    cols = ["refused", "electrode_rows", "strength_mV", "timing_us", "impedance_pct", "may_start", "limit_mA"]
    with open(ROOT / "results/missed_size.csv", "w", newline="") as f:
        w = csv.DictWriter(f, ["set", "id", "file", "line", "old", "new", *cols], extrasaction="ignore"); w.writeheader(); w.writerows(done)
    print(len(done), "looked at;", sum(not any(m[c] for c in cols) for m in done), "make no difference with two different electrodes")
    for m in done: print(m["set"][10:], m["file"].split("/")[-1], m["line"], "|", " ".join(m["new"].split())[:90], "|", {c: m[c] for c in cols if m[c]} or "nothing")
