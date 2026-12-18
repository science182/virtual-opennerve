"""False-alarm check. (1) Rules on the fixed copy, 10 times: any flag is a false alarm.
(2) Every planted change the rules caught: is the fingerprint the same as the clean copy's?
If so, a rule fired although nothing the fingerprint records changed; those are listed for reading by hand."""
import csv, os, pathlib, shutil, subprocess, sys, tempfile, json, concurrent.futures
HERE = pathlib.Path(__file__).resolve().parent.parent / "firmware_check"
sys.path[:0] = [str(HERE), str(HERE.parent)]
import fixes, plant
def rules(root, *a):
    return subprocess.run([sys.executable, str(HERE / "rules.py"), *a], capture_output=True, text=True, timeout=600,
                          env={**os.environ, "OPENNERVE_FW": str(root)}).stdout
with tempfile.TemporaryDirectory(prefix="clean-") as d:
    clean = fixes.make_copy(d)
    flags = [sum(bool(v) for x in rules(clean).splitlines() for v in json.loads(x).values()) for _ in range(10)]
    print("clean copy, 10 runs, rules broken each run:", flags, flush=True)
    same = rules(clean, "fingerprint")
    byid = {m["id"]: m for m in plant.mistakes(clean)} | {m["id"]: m for m in plant.new_mistakes(clean)}
    caught = [r for f in ("final", "new") for r in csv.DictReader(open(HERE.parent / f"results/planted_{f}.csv")) if r["result"] == "caught"]
    def one(r):
        m = byid[r["id"]]
        with tempfile.TemporaryDirectory(prefix="plant-") as t:
            root = pathlib.Path(t); shutil.copytree(clean, root, dirs_exist_ok=True)
            p = root / plant.FW_DIR / m["file"]; lines = p.read_text().split("\n")
            for i, text in m.get("edits", {m["line"] - 1: m.get("text")}).items(): lines[i] = text
            p.write_text("\n".join(lines))
            try: fp = rules(root, "fingerprint")
            except subprocess.TimeoutExpired: fp = "hang"
        return r, fp == same
    with concurrent.futures.ThreadPoolExecutor(10) as pool:
        res = list(pool.map(one, caught))
    quiet = [r for r, s in res if s]
    print(f"caught {len(res)}; fingerprint unchanged in {len(quiet)}")
    for r in quiet: print(r["id"], r["file"], r["line"], r["noticed_by"], "|", r["old"], "->", r["new"])
