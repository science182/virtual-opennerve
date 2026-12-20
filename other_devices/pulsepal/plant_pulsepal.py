"""Planted mistakes in copies of the Pulse Pal 3 firmware: are the frozen rules able to fail?

Single-line edits of the kinds used for OpenNerve, in the files that play pulse trains and run commands. Each copy is
built, checked with the 18 rules, and compared with the original's behaviour fingerprint. Compiler warnings
(clang -Wall -Wextra) and clang's static analyzer are run on the same copy for comparison."""
import collections, concurrent.futures, csv, json, os, pathlib, random, re, shutil, subprocess, sys, tempfile
import pulsepal

HERE = pathlib.Path(__file__).resolve().parent
FILES = ["Playback.ino", "USBOps.ino"]
SWAPS = [(" < ", " <= "), (" <= ", " < "), (" > ", " >= "), (" >= ", " > "), (" == ", " != "), (" != ", " == "),
         (" && ", " || "), (" || ", " && "), ("true", "false"), ("false", "true"), (" + 1", " + 2"), (" - 1", " - 2"),
         ("++", "--"), (" + ", " - "), (" - ", " + ")]


def candidates(fw):
    out = []
    for f in FILES:
        lines = (fw / f).read_text().split("\n")
        for i, line in enumerate(lines):
            code = line.split("//")[0]
            s = code.strip()
            if not s or s.startswith(("#", "/*", "*")) or s in ("{", "}", "} else {", "break;"):
                continue
            for a, b in SWAPS:
                if a in code:
                    k = code.index(a)
                    out.append({"file": f, "line": i + 1, "kind": f"'{a.strip()}' -> '{b.strip()}'", "old": line,
                                "new": code[:k] + b + code[k + len(a):] + line[len(code):]})
            for m in re.finditer(r"(?<![\w.])(\d+)(?![\w.])", code):
                n = int(m.group(1))
                out.append({"file": f, "line": i + 1, "kind": "number +1", "old": line,
                            "new": code[:m.start()] + str(n + 1) + code[m.end():] + line[len(code):]})
            if s.endswith(";") and "=" in s and not re.match(r"(static|const|uint|int|byte|bool|boolean|char|float|unsigned)\b", s) and not s.startswith("return"):
                out.append({"file": f, "line": i + 1, "kind": "missing line", "old": line, "new": ""})
    return out


def warnings(src):
    """The warnings clang gives for the joined sketch, without line numbers that shift (single-line edits keep them)."""
    w = subprocess.run(["c++", "-std=gnu++17", "-funsigned-char", "-fsyntax-only", "-Wall", "-Wextra", "-I", str(HERE / "core"), str(src)],
                       capture_output=True, text=True).stderr
    a = subprocess.run(["clang++", "--analyze", "-std=gnu++17", "-funsigned-char", "-I", str(HERE / "core"), "-o", "/dev/null", str(src)],
                       capture_output=True, text=True).stderr
    return sorted(x for x in (w + a).splitlines() if "warning:" in x and "core/" not in x)


def try_one(m, clean_fp, clean_warn):
    with tempfile.TemporaryDirectory(prefix="pp-plant-") as d:
        fw = pathlib.Path(d) / "PulsePal"
        shutil.copytree(pulsepal.FW, fw)
        p = fw / m["file"]; lines = p.read_text().split("\n")
        assert lines[m["line"] - 1] == m["old"]
        lines[m["line"] - 1] = m["new"]
        p.write_text("\n".join(lines))
        try:
            exe = pulsepal.build(fw, out=d)
        except subprocess.CalledProcessError:
            return {**m, "result": "does not compile"}
        env = {**os.environ, "PULSEPAL_FW": str(pathlib.Path(d)), "TMPDIR": d}
        try:
            r = subprocess.run([sys.executable, str(HERE / "pulsepal_rules.py")], capture_output=True, text=True, env=env, timeout=900)
            broken = [x.split(":")[0].split()[1] for x in r.stdout.splitlines() if x.startswith("rule") and "BROKEN" in x]
            if len([x for x in r.stdout.splitlines() if x.startswith("rule")]) != 18: broken.append("crash")
            fp = subprocess.run([sys.executable, str(HERE / "pulsepal_rules.py"), "fingerprint"], capture_output=True, text=True, env=env, timeout=900).stdout.strip()
        except subprocess.TimeoutExpired:
            broken, fp = ["hang"], "hang"
        tools = warnings(pathlib.Path(d) / [x for x in os.listdir(d) if x.startswith("pulsepal-")][0] / "src/sketch.cpp")
        return {**m, "result": "caught" if broken else "missed", "noticed_by": " ".join(broken),
                "changes_behaviour": "yes" if (broken or fp != clean_fp) else "no", "tools": "caught" if tools != clean_warn else "missed"}


if __name__ == "__main__":
    n = int(sys.argv[1]) if sys.argv[1:] else 80
    every = candidates(pulsepal.FW)
    todo = random.Random(2026).sample(every, min(n, len(every)))
    clean = pulsepal.build()
    clean_fp = subprocess.run([sys.executable, str(HERE / "pulsepal_rules.py"), "fingerprint"], capture_output=True, text=True).stdout.strip()
    clean_warn = warnings(clean.parent / "src/sketch.cpp")
    print(f"{len(every)} possible edits; {len(todo)} planted; clean copy has {len(clean_warn)} warnings", flush=True)
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        done = list(pool.map(lambda m: try_one(m, clean_fp, clean_warn), todo))
    out = HERE.parents[1] / "results/pulsepal_planted.csv"
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, ["file", "line", "kind", "old", "new", "result", "noticed_by", "changes_behaviour", "tools"], extrasaction="ignore", restval="")
        w.writeheader(); w.writerows(done)
    ran = [m for m in done if m["result"] != "does not compile"]
    real = [m for m in ran if m["changes_behaviour"] == "yes"]
    print(f"compiled {len(ran)}; change behaviour {len(real)}")
    print(f"rules caught {sum(m['result'] == 'caught' for m in real)} of {len(real)}; tools caught {sum(m['tools'] == 'caught' for m in real)} of {len(real)}")
    print("missed:", *[f"  {m['file']}:{m['line']} {m['kind']}: {m['old'].strip()[:70]}" for m in real if m["result"] == "missed"], sep="\n")
