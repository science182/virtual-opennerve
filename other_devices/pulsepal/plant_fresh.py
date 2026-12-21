"""Scores rules 1-37 on new planted mistakes, drawn after rules 19-37 and their checks were committed.

Same edit generator as plant_pulsepal.py, leaving out the 120 edits of the first set. A mistake changes behaviour if
audit/pulsepal_wide.py sees a difference (its 'loose' comparison) or a rule catches it. Rules 1-18 are also scored alone.
Usage: python plant_fresh.py N"""
import concurrent.futures, csv, hashlib, json, os, pathlib, random, shutil, subprocess, sys, tempfile
import pulsepal, plant_pulsepal as plant
HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "audit"))
import pulsepal_wide as wide
SEED = 20261221
SAVE = pathlib.Path(tempfile.gettempdir()) / "pulsepal-fresh-results"      # delete to start again


def broken(script, n, env):
    try: r = subprocess.run([sys.executable, str(HERE / script)], capture_output=True, text=True, env=env, timeout=1200)
    except subprocess.TimeoutExpired: return ["hang"]
    rows = [x for x in r.stdout.splitlines() if x.startswith("rule")]
    return [x.split(":")[0].split()[1] for x in rows if "BROKEN" in x] + (["crash"] if len(rows) != n else [])


def one(m):
    """One mistake's result, saved as soon as it is known, so an interrupted run carries on where it stopped."""
    f = SAVE / (hashlib.sha256(repr((m["file"], m["line"], m["new"])).encode()).hexdigest()[:16] + ".json")
    if not f.exists(): f.write_text(json.dumps(score(m)))
    return json.loads(f.read_text())


def score(m):
    with tempfile.TemporaryDirectory(prefix="pp-fresh-") as d:
        fw = pathlib.Path(d) / "PulsePal"; shutil.copytree(pulsepal.FW, fw)
        p = fw / m["file"]; lines = p.read_text().split("\n")
        assert lines[m["line"] - 1] == m["old"]
        lines[m["line"] - 1] = m["new"]; p.write_text("\n".join(lines))
        try: exe = pulsepal.build(fw, out=d)
        except subprocess.CalledProcessError: return {**m, "result": "does not compile"}
        env = {**os.environ, "PULSEPAL_FW": d, "TMPDIR": d}
        a, b = broken("pulsepal_rules.py", 18, env), broken("pulsepal_rules2.py", 19, env)
        s, l, where = wide.differ(CLEAN, wide.behave(exe))
        tools = plant.warnings(exe.parent / "src/sketch.cpp")
    return {**m, "result": "caught" if a or b else "missed", "rules_1_18": " ".join(a), "rules_19_37": " ".join(b), "wide_strict": "yes" if s else "no",
            "wide_loose": "yes" if l else "no", "changes_behaviour": "yes" if a or b or l else "no", "tools": "caught" if tools != CLEAN_WARN else "missed", "where": "; ".join(where[:4])}


if __name__ == "__main__":
    old = {(m["file"], int(m["line"]), m["new"]) for m in csv.DictReader(open(ROOT / "results/pulsepal_planted.csv"))}
    left = [m for m in plant.candidates(pulsepal.FW) if (m["file"], m["line"], m["new"]) not in old]
    todo = random.Random(SEED).sample(left, int(sys.argv[1]))
    SAVE.mkdir(exist_ok=True)
    exe = pulsepal.build(); CLEAN = wide.behave(exe); CLEAN_WARN = plant.warnings(exe.parent / "src/sketch.cpp")
    assert not wide.differ(CLEAN, wide.behave(exe))[0] and not broken("pulsepal_rules.py", 18, os.environ) and not broken("pulsepal_rules2.py", 19, os.environ)
    print(f"{len(left)} edits left; {len(todo)} planted, seed {SEED}", flush=True)
    with concurrent.futures.ThreadPoolExecutor(8) as pool: done = list(pool.map(one, todo))
    cols = ["file", "line", "kind", "old", "new", "result", "rules_1_18", "rules_19_37", "changes_behaviour", "wide_strict", "wide_loose", "tools", "where"]
    with open(ROOT / "results/pulsepal_fresh.csv", "w", newline="") as f:
        w = csv.DictWriter(f, cols, restval=""); w.writeheader(); w.writerows(done)
    done = list({(m["file"], m["line"], m["new"]): m for m in done}.values())      # the generator can make one edit two ways: count it once
    print(f"{len(done)} different edits")
    ran = [m for m in done if m["result"] != "does not compile"]
    real = [m for m in ran if m["changes_behaviour"] == "yes"]
    print(f"compiled {len(ran)}; change behaviour {len(real)}")
    for name, sel in (("all", real), ("Playback.ino", [m for m in real if m["file"] == "Playback.ino"]), ("USBOps.ino", [m for m in real if m["file"] == "USBOps.ino"])):
        n = len(sel); k = lambda f: sum(bool(f(m)) for m in sel)
        print(f"{name}: rules 1-37 {k(lambda m: m['result'] == 'caught')}/{n}, rules 1-18 alone {k(lambda m: m['rules_1_18'])}/{n}, tools {k(lambda m: m['tools'] == 'caught')}/{n}")
    print("caught only by a hang or crash:", [f"{m['file']}:{m['line']}" for m in real if m["result"] == "caught" and not set((m["rules_1_18"] + " " + m["rules_19_37"]).split()) - {"hang", "crash"}])
    for m in real:
        if m["result"] == "missed": print(f"missed {m['file']}:{m['line']} {m['kind']} tools={m['tools']} | {m['old'].strip()[:80]} | {m['where']}")
