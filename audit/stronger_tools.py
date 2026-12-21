"""A tougher baseline: clang with every warning and every general analyzer check, on the same planted mistakes.

The scores quote "ordinary tools" as clang -Wall -Wextra plus clang --analyze with its default checks. This asks how much
of the gap is just those settings. Plan, written and committed before the first run:
- Strict tools: clang -Weverything, plus the analyzer with all of its core, cplusplus, deadcode, nullability, optin, security
  and unix checks and the experimental (alpha) ones of the same kinds. Left out: checks for Apple, WebKit and Fuchsia code.
- Every planted mistake in the four saved sets that compiled, against the same clean code as before.
- Caught = the list of messages (without line numbers) differs from the clean code's in any way, as before. That favours the
  tools: a message that only disappears or is reworded counts. "new" = at least one message the clean code doesn't give.
- "Changes behaviour" is taken from the saved results, wider re-checks included. Rule results are not re-run.
- Also counted: messages on the clean code, and mistakes flagged that change nothing we can see.
Whatever comes out is reported next to the original tool scores. This is not a test of commercial or MISRA checkers.

Usage: python audit/stronger_tools.py [every Nth mistake, for a trial]"""
import collections, concurrent.futures, csv, pathlib, re, shutil, subprocess, sys, tempfile
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "firmware_check"), str(ROOT / "other_devices/pulsepal")]
import fixes, plant, pulsepal                                                                                   # noqa: E402

KINDS = ["core", "cplusplus", "deadcode", "nullability", "optin", "security", "unix"]
ALPHA = ["alpha.core", "alpha.clone", "alpha.cplusplus", "alpha.deadcode", "alpha.security", "alpha.unix"]
FLAGS = (["-Weverything", "-fsyntax-only", "-ferror-limit=0"],
         ["--analyze", "--analyzer-output", "text", "-Xclang", "-analyzer-checker=" + ",".join(KINDS + ALPHA),
          "-Xclang", "-analyzer-config", "-Xclang", "aggressive-binary-operation-simplification=true"])   # the C++ iterator checks need this


def says(base, src):
    out = []
    for flags in FLAGS:
        r = subprocess.run([*base, *flags, str(src)], capture_output=True, text=True, errors="replace")
        if r.returncode: raise RuntimeError(r.stderr[-2000:])
        out += [m[2] for m in re.finditer(r"^(.*?):\d+:\d+: warning: (.*)$", r.stderr, re.M) if "pulsepal/core/" not in m[1]]
    return collections.Counter(out)


def edit(path, changes):
    lines = path.read_text().split("\n")
    for i, text in changes.items(): lines[i] = text
    path.write_text("\n".join(lines))


def opennerve(root, file):
    fw = root / plant.FW_DIR
    inc = [plant.HERE / "stubs", *[fw / p for p in ("App/Config", "App/Functions/Inc", "App/Inc", "App/Inc/DVT", "App/Bsp/Inc", "Core/Inc")]]
    return says(["clang", "-std=gnu11", "-fno-color-diagnostics", *(["-D_Float64=double"] if sys.platform == "darwin" else []), *[f"-I{i}" for i in inc]], fw / file)


def pulse(fw, out):
    exe = pulsepal.build(fw, out=out)
    return says(["clang++", "-std=gnu++17", "-funsigned-char", "-fno-color-diagnostics", "-I", str(pulsepal.HERE / "core")], exe.parent / "src/sketch.cpp")


def one(m):
    with tempfile.TemporaryDirectory(prefix="strict-") as d:
        d = pathlib.Path(d)
        if m["set"].startswith("OpenNerve"):
            copy = COPY[m["set"].split()[1]]
            shutil.copytree(CLEAN[copy], d, dirs_exist_ok=True)
            edit(d / plant.FW_DIR / m["file"], m["edits"])
            said, quiet = opennerve(d, m["file"]), QUIET[copy, m["file"]]
        else:
            shutil.copytree(pulsepal.FW, d / "PulsePal")
            edit(d / "PulsePal" / m["file"], m["edits"])
            said, quiet = pulse(d / "PulsePal", d), QUIET["pulse"]
    new = sorted((said - quiet).elements())
    return {**m, "strict": "caught" if said != quiet else "missed", "strict_new": "yes" if new else "no", "says": " | ".join(new[:3])}


COPY = {"tune": "fixes 1-7", "final": "fixes 1-7", "new": "fixes 1-8"}      # fix 8 was added after the first two sets were scored


def saved(name): return [r for r in csv.DictReader(open(ROOT / f"results/{name}.csv")) if r["result"] != "does not compile"]


def load():
    wide = {r["id"] for r in saved("wide_fingerprint") if r["changes_at_wide_settings"] == "yes"}
    every = {c: {m["id"]: m for m in plant.mistakes(CLEAN[c]) + plant.new_mistakes(CLEAN[c])} for c in CLEAN}
    out = []
    for name in ("tune", "final", "new"):
        for r in saved(f"planted_{name}"):
            m = every[COPY[name]][r["id"]]
            assert (m["file"], str(m["line"]), m["new"]) == (r["file"], r["line"], r["new"])
            out.append({**r, "set": f"OpenNerve {name}", "edits": m.get("edits", {m["line"] - 1: m.get("text")}), "real": "yes" if r["changes_behaviour"] == "yes" or r["id"] in wide else "no"})
    for name in ("wide", "fresh"):
        rows = {(r["file"], r["line"], r["new"]): r for r in saved(f"pulsepal_{name}")}.values()
        for r in rows:
            assert (pulsepal.FW / r["file"]).read_text().split("\n")[int(r["line"]) - 1] == r["old"]
            real = "yes" in (r["changes_behaviour"], r["wide_loose"]) if name == "wide" else r["changes_behaviour"] == "yes"
            out.append({**r, "set": f"Pulse Pal {'first' if name == 'wide' else 'fresh'}", "edits": {int(r["line"]) - 1: r["new"]}, "real": "yes" if real else "no"})
    return out


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="strict-clean-") as d:
        CLEAN = {f"fixes 1-{n}": fixes.make_copy(f"{d}/{n}", [k for k in fixes.FIXES if k <= n]) for n in (7, 8)}
        QUIET = {(c, f): opennerve(CLEAN[c], f) for c in CLEAN for f in plant.SCOPE}
        QUIET["pulse"] = pulse(pulsepal.FW, d)
        assert QUIET["pulse"] == pulse(pulsepal.FW, d) and all(opennerve(CLEAN[c], f) == QUIET[c, f] for c in CLEAN for f in plant.SCOPE), "not repeatable"
        print("messages on the clean code: OpenNerve", sum(QUIET["fixes 1-8", f].total() for f in plant.SCOPE), "in", len(plant.SCOPE), "files; Pulse Pal", QUIET["pulse"].total(), flush=True)
        todo = load()[::int(sys.argv[1]) if sys.argv[1:] else 1]
        with concurrent.futures.ThreadPoolExecutor(8) as pool: done = list(pool.map(one, todo))
    if not sys.argv[1:]:
        with open(ROOT / "results/stronger_tools.csv", "w", newline="") as f:
            w = csv.DictWriter(f, ["set", "file", "line", "old", "new", "real", "result", "tools", "strict", "strict_new", "says"], extrasaction="ignore")
            w.writeheader(); w.writerows(done)
    for s in dict.fromkeys(m["set"] for m in done):
        real = [m for m in done if m["set"] == s and m["real"] == "yes"]; rest = [m for m in done if m["set"] == s and m["real"] == "no"]
        k = lambda f, v="caught": sum(m[f] == v for m in real)
        both = sum(m["strict"] == "caught" and m["result"] == "missed" for m in real)
        print(f"{s}: {len(real)} change behaviour; rules {k('result')}, usual tools {k('tools')}, strict tools {k('strict')} ({k('strict_new', 'yes')} with a new message); "
              f"strict tools caught {both} the rules missed; flagged {sum(m['strict'] == 'caught' for m in rest)} of {len(rest)} that change nothing seen")
