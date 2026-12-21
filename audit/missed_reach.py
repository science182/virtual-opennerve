"""How far do the missed mistakes reach? Plan, written and committed before the first run on planted mistakes.

178 planted changes on the two scored OpenNerve sets change something and break no rule (59 final, 119 new). "Changes something" is a hash
of every pin change, converter write, delay, watchdog refresh and log call, in order. So swapping two set-up lines counts, even
if the electrodes never notice. This sorts each miss by the most important thing that differs from the clean copy:
  1 output    the electrode connections or strength in any half-cycle, pulse timing, supply voltage, impedance reading, whether
              therapy may start, a saved setting, or anything left on after a stop
  2 warning   none of those, but a count behind an existing safety rule differs (electrodes switched or connected live or before
              the converter is ready, shorter settling time, longer watchdog gap), or what is logged differs
  3 order     only the order, number or length of internal steps
Settings tried: the two samples the scores already use (rules.py: fingerprint and fingerprint_wide), same seeds.
Scores do not change: every one of these still counts as missed. Level 3 is not proof of harmless: the model records electrodes
at fixed moments, so states lasting microseconds between two steps, and effects of real parts, are not judged.

Usage: python audit/missed_reach.py [every Nth, for a trial]"""
import collections, concurrent.futures, csv, json, os, pathlib, random, shutil, subprocess, sys, tempfile, zlib
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "audit"), str(ROOT / "firmware_check"), str(ROOT)]
LEVEL = {"waveform": 1, "timing": 1, "supply": 1, "impedance": 1, "may start": 1, "saved settings": 1, "left on": 1,
         "safety counts": 2, "settle and watchdog": 2, "log calls": 2, "log text": 2, "steps": 3}


def parts():
    import rules as r
    out = collections.defaultdict(list)
    facts = {"supply": ["supply_v"], "log calls": ["starts_logged", "stops_logged", "impedances_logged", "highs_logged"], "settle and watchdog": ["longest_gap_ms", "settle_ms", "step_ms"],
             "safety counts": ["switched_live", "source2_used", "wrong_electrode", "connected_unready", "connected_live", "output_b_used"]}

    def look(s, halves):
        got = s.run(halves)
        out["waveform"].append(None if got is None else zlib.crc32(got.tobytes())); out["timing"].append(s.timer())
        for name, keys in facts.items(): out[name].append([s.facts()[k] for k in keys])
        s.stop(); out["left on"].append(s.still_on())

    def after(s):
        out["saved settings"].append([s.get(k) for k in ("SP02", "SP03", "SP04", "SP13")]); out["steps"].append(s.history())
        for name, keys in facts.items(): out[name].append([s.facts()[k] for k in keys])
        out["left on"].append(s.still_on())
    rnd = random.Random(1); s = r.Stimulator()                                                      # as fingerprint()
    for i in range(60):
        s = s if i % 3 else r.Stimulator()
        for key in ("SP02", "SP03", "SP04", "SP05", "SP06", "SP07", "SP08", "SP09", "SP10", "SP13"):
            low, high, _, step = r.VALUES[key]
            high = {"SP04": 100, "SP07": 20, "SP08": 20}.get(key, high)
            s.set(key, low + step * rnd.randrange(round((high - low) / step) + 1))
        look(s, int(min(4000, 2.4 * s.get("SP04") * (s.get("SP07") + s.get("SP08")))))
        out["impedance"].append(round(s.impedance(rnd.choice((0, 300, 800, 1500, 3000)))))
        out["may start"].append(s.therapy_starts_after_impedance_test(rnd.choice((0, 300, 440, 460, 800, 3000))))
        after(s)
    rnd = random.Random(2)                                                                          # as fingerprint_wide()
    for i in range(40):
        s = r.Stimulator()
        for key in ("SP02", "SP03", "SP05", "SP06", "SP09", "SP10", "SP13"):
            low, high, _, step = r.VALUES[key]
            s.set(key, low + step * rnd.randrange(round((high - low) / step) + 1))
        if i % 2: s.set("SP04", rnd.choice((101, 150, 250, 400, 500, 625, 800, 1000, 1250, 1500, 2000))); s.set("SP07", 10); s.set("SP08", rnd.choice((0, 10)))
        else: s.set("SP04", rnd.choice((1, 2, 3))); s.set("SP07", rnd.choice((30, 60, 120, 300))); s.set("SP08", rnd.choice((0, 30, 300)))
        look(s, int(min(40000, 2.4 * s.get("SP04") * (s.get("SP07") + s.get("SP08"))))); after(s)
    out["log text"] = r._sanitized("log_main.c", r.FW / "App/Functions/Src/app_func_logs.c")().stdout
    return {k: zlib.crc32(repr(v).encode()) for k, v in out.items()}


def ask(root):
    r = subprocess.run([sys.executable, __file__, "parts"], capture_output=True, text=True, timeout=600, env={**os.environ, "OPENNERVE_FW": str(root)})
    if r.returncode: raise RuntimeError(r.stderr[-1500:])
    return json.loads(r.stdout)


if __name__ == "__main__":
    if sys.argv[1:] == ["parts"]: print(json.dumps(parts())); sys.exit()
    import fixes, plant, stronger_tools as st
    with tempfile.TemporaryDirectory(prefix="reach-") as d:
        st.CLEAN = {f"fixes 1-{n}": fixes.make_copy(f"{d}/{n}", [k for k in fixes.FIXES if k <= n]) for n in (7, 8)}
        same = {c: ask(root) for c, root in st.CLEAN.items()}
        assert all(ask(root) == same[c] for c, root in st.CLEAN.items()), "not repeatable"
        todo = [m for m in st.load() if m["set"] in ("OpenNerve final", "OpenNerve new") and m["real"] == "yes" and m["result"] == "missed"]
        print(len(todo), "missed changes", flush=True)
        todo = todo[::int(sys.argv[1]) if sys.argv[1:] else 1]

        def one(m):
            copy = st.COPY[m["set"].split()[1]]
            with tempfile.TemporaryDirectory(prefix="reach-") as t:
                shutil.copytree(st.CLEAN[copy], t, dirs_exist_ok=True)
                st.edit(pathlib.Path(t) / plant.FW_DIR / m["file"], m["edits"])
                got = ask(t)
            diff = sorted((k for k in LEVEL if got[k] != same[copy][k]), key=LEVEL.get)
            return {**m, "level": LEVEL[diff[0]] if diff else 0, "differs": ", ".join(diff)}
        with concurrent.futures.ThreadPoolExecutor(8) as pool: done = list(pool.map(one, todo))
    if not sys.argv[1:]:
        with open(ROOT / "results/missed_reach.csv", "w", newline="") as f:
            w = csv.DictWriter(f, ["set", "id", "file", "line", "kind", "old", "new", "level", "differs"], extrasaction="ignore"); w.writeheader(); w.writerows(done)
    for s in ("OpenNerve final", "OpenNerve new"):
        mine = [m for m in done if m["set"] == s]; n = collections.Counter(m["level"] for m in mine)
        print(f"{s}: {len(mine)} missed; output {n[1]}, warning {n[2]}, order only {n[3]}, no difference seen {n[0]}")
        for k in dict.fromkeys(m["kind"] for m in mine): print("   ", k, dict(sorted(collections.Counter(m["level"] for m in mine if m["kind"] == k).items())))
