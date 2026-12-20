"""Do the planted changes judged 'no effect' really have none?
The scoring fingerprint samples 1-100 Hz and trains up to 20 s. This re-checks every change it called
'no effect', and every caught change it couldn't see, at 100-2000 Hz and trains of 20-300 s."""
import csv, os, pathlib, shutil, subprocess, sys, tempfile, concurrent.futures
HERE = pathlib.Path(__file__).resolve().parent.parent / "firmware_check"
sys.path[:0] = [str(HERE), str(HERE.parent)]
import fixes, plant
def wide(root, mode="fingerprint-wide"):
    try:
        r = subprocess.run([sys.executable, str(HERE / "rules.py"), mode], capture_output=True, text=True,
                           timeout=600, env={**os.environ, "OPENNERVE_FW": str(root)})
        return r.stdout.strip() or "crash"
    except subprocess.TimeoutExpired:
        return "hang"
with tempfile.TemporaryDirectory(prefix="clean-") as d:
    clean = fixes.make_copy(d)
    same = {wide(clean) for _ in range(3)}
    assert len(same) == 1, "wide fingerprint is not repeatable"
    same = same.pop()
    narrow = wide(clean, "fingerprint")
    byid = {m["id"]: m for m in plant.mistakes(clean)} | {m["id"]: m for m in plant.new_mistakes(clean)}
    todo = [(f, r) for f in ("final", "new") for r in csv.DictReader(open(HERE.parent / f"results/planted_{f}.csv"))
            if (r["result"] == "missed" and r["changes_behaviour"] == "no") or r["result"] == "caught"]
    def one(fr):
        f, r = fr; m = byid[r["id"]]
        with tempfile.TemporaryDirectory(prefix="plant-") as t:
            root = pathlib.Path(t); shutil.copytree(clean, root, dirs_exist_ok=True)
            p = root / plant.FW_DIR / m["file"]; lines = p.read_text().split("\n")
            for i, text in m.get("edits", {m["line"] - 1: m.get("text")}).items(): lines[i] = text
            p.write_text("\n".join(lines))
            if r["result"] == "caught" and wide(root, "fingerprint") != narrow:
                return None                     # the scoring fingerprint already saw this one
            return f, r, wide(root) != same
    with concurrent.futures.ThreadPoolExecutor(10) as pool:
        res = [x for x in pool.map(one, todo) if x]
out = HERE.parent / "results/wide_fingerprint.csv"
with open(out, "w", newline="") as fh:
    w = csv.writer(fh); w.writerow(["half", "id", "file", "line", "result", "old", "new", "changes_at_wide_settings"])
    for f, r, ch in res: w.writerow([f, r["id"], r["file"], r["line"], r["result"], r["old"], r["new"], "yes" if ch else "no"])
for f in ("final", "new"):
    miss = [ch for h, r, ch in res if h == f and r["result"] == "missed"]
    print(f"{f}: {len(miss)} 'no effect' misses re-checked; {sum(miss)} do change output at wide settings")
qc = [(r["id"], ch) for h, r, ch in res if r["result"] == "caught"]
print("quiet caught changes now visible:", sum(c for _, c in qc), "of", len(qc), qc)
