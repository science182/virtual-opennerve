"""Plants one small mistake at a time in the fixed firmware and records which safety rules notice.

Every mistake the operators below can make in the listed functions is used. Mistakes are split in two by a hash:
"tune" (rules.py may be improved by looking at these) and "final" (scored once, after rules.py is frozen).

Run: python firmware_check/plant.py tune|final|new
"""
import collections
import concurrent.futures
import csv
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
from firmware import HERE                                                           # noqa: E402
import fixes                                                                        # noqa: E402

FW_DIR = "Gen2 PCBA/FW-MCU-H2/FW-NIH-MCU-H2"
SCOPE = {
    fixes.STIM: ["generate_sine_wave", "sel_ch_src_set", "sel_ch_snk_set", "sel_ch_set", "sel_ch_srcsnk_set", "imp_sel_set",
                 "app_func_stim_hv_supply_set", "app_func_stim_vdds_sup_enable", "app_func_stim_dac_volt_set", "app_func_stim_dac1_ramp_set",
                 "app_func_stim_iout_to_dac", "app_func_stim_stimulus_enable", "app_func_stim_mux_enable", "app_func_stim_sel_set",
                 "app_func_stim_curr_src_set", "app_func_stim_circuit_para1_set", "app_func_stim_stim1_start", "app_func_stim_stim1_stop",
                 "app_func_stim_stim1_cb", "app_func_stim_off"],
    fixes.THERAPY: ["app_mode_therapy_start", "app_mode_therapy_stop"],
    fixes.IMP: ["app_mode_impedance_test_get", "app_mode_impedance_test_handler"],
    "App/Functions/Src/app_func_measurement.c": ["app_func_meas_imp_enable", "app_func_meas_imp_sel_set", "app_func_meas_imp_sampPoints_get",
                                                "app_func_meas_imp_volt_meas", "app_func_meas_imp_volt_calc", "app_func_meas_imp_calc"],
    fixes.LOGS: ["app_func_logs_timestamp_gen", "app_func_logs_event_write"],
}
OPERATORS = {
    "comparison": [(r"(?<![<>=!-])<(?![<=])", "<="), (r"<=", "<"), (r"(?<![->])>(?![>=])", ">="), (r">=", ">"), (r"==", "!="), (r"!=", "==")],
    "true/false": [(r"\btrue\b", "false"), (r"\bfalse\b", "true"), (r"\bGPIO_PIN_SET\b", "GPIO_PIN_RESET"), (r"\bGPIO_PIN_RESET\b", "GPIO_PIN_SET")],
    "arithmetic": [(r" \+ ", " - "), (r" - ", " + "), (r" \* (?=[\w(])", " / "), (r" / ", " * "), (r" && ", " || "), (r" \|\| ", " && ")],
    "off by one": [(r"(?<![\w.])([0-9]+)(U?)\b(?![.\w])", lambda m: f"{int(m[1]) + 1}{m[2]}")],
    "wrong channel": [(r"\b(ch|snk|SNK|CH)([1-4])(?!\d)", lambda m: f"{m[1]}{int(m[2]) % 4 + 1}"), (r"STIMA_SEL_STIM1", "STIMA_SEL_STIM2"),
                      (r"STIMB_SEL_STIM1", "STIMB_SEL_STIM2"), (r"sel_positive\b", "sel_negative"), (r"sel_negative\b", "sel_positive")],
    "missing line": [(r"^\s*(?!return|break|uint|int|bool|_Float64|char|const|static|RTC_|DAC8|Stim|Current|//|\}|\.)\w[\w.\->\[\]]*\s*(\(.*\)|[-+*]?=.*);.*$", "")],
}


OTHER_MODE = re.compile(r"src2|SRC2|STIM2|stim2|sine_|SINE|VNSB|vnsb|pulseWave2")     # nerve-block mode


def functions(text, names):
    """Line numbers inside the named functions."""
    lines, inside = text.split("\n"), []
    for name in names:
        starts = [i for i, x in enumerate(lines) if re.match(rf"^[\w\s\*]*\b{name}\(.*\)\s*\{{?\s*$", x)]
        if len(starts) != 1:
            raise ValueError(f"{name}: found {len(starts)}")
        end = next(i for i in range(starts[0] + 1, len(lines)) if lines[i].startswith("}"))
        inside += range(starts[0] + 1, end)
    return lines, inside


# A second set of mistake types, added after the first set had been used up. rules.py was frozen before these were scored.
MIXED_UP = [("anode", "cathode"), ("ramp_up", "ramp_down"), ("rampUp", "rampDown"), ("train_on", "train_off"), ("trainOn", "trainOff"),
            ("Width", "Period"), ("width", "period"), ("BufferA", "BufferB"), ("impVoltageA", "impVoltageB"), ("snkP", "snkN"), ("maxV", "minV"),
            ("sel_ch_snk_set", "sel_ch_src_set"), ("stimA", "stimB"), ("Minutes", "Hours"), ("Month", "Date"), ("startPoint", "stopPoint")]
NEW_OPERATORS = {
    "wrong variable": [(re.escape(x), y) for a, b in MIXED_UP for x, y in ((a, b), (b, a))],
    "wrong units": [(r"\b1000000(?=\D)", "1000"), (r"\b1000(?![0-9])", "100"), (r"\b1000(?![0-9])", "10000")],
    "narrow type": [(r"\buint32_t\b", "uint16_t"), (r"\buint16_t\b", "uint8_t"), (r"\b_Float64\b(?!\))", "int")],
    "inverted condition": [(r"if \((?!.*[!=]=)(.*)\)(\s*\{?)$", lambda m: f"if (!({m[1]})){m[2]}")],
}
STATEMENT = re.compile(r"^(\s+)(?!return|break|uint|int|bool|_Float64|char|const|static|RTC_|DAC8|Stim|Current)\w[\w.\->\[\]]*\s*(\(.*\)|[-+*]?=.*);$")


def new_mistakes(root):
    old = {(m["file"], m["line"], m["new"]) for m in mistakes(root)}
    out = {}

    def add(file, line, kind, code, edits, new):
        if (file, line + 1, new) not in old and new != code.strip():
            out[file, line + 1, new] = {"file": file, "line": line + 1, "kind": kind, "old": code.strip(), "new": new, "edits": edits}
    for file, names in SCOPE.items():
        lines, usable = usable_lines(root, file, names)
        settings = sorted({x for code in usable.values() for x in re.findall(r"SPID_\w+", code)})
        for i, code in usable.items():
            for kind, rules in NEW_OPERATORS.items():
                for pattern, new in rules:
                    for m in re.finditer(pattern, code):
                        text = code[:m.start()] + (new(m) if callable(new) else new) + code[m.end():]
                        add(file, i, kind, code, {i: text}, text.strip())
            for m in re.finditer(r"SPID_\w+", code):
                text = code[:m.start()] + settings[(settings.index(m[0]) + 1) % len(settings)] + code[m.end():]
                add(file, i, "wrong setting", code, {i: text}, text.strip())
            if STATEMENT.match(code):
                add(file, i, "repeated line", code, {i: code + " " + code.strip()}, code.strip() + " " + code.strip())
                after = usable.get(i + 1, "")
                if STATEMENT.match(after) and after != code and STATEMENT.match(after)[1] == STATEMENT.match(code)[1]:
                    add(file, i, "swapped lines", code, {i: after, i + 1: code}, after.strip() + " " + code.strip())
    for (file, line, new), m in out.items():
        m["id"], m["half"] = hashlib.sha256(f"{file}:{line}:{new}".encode()).hexdigest()[:10], "new"
    return list(out.values())


def usable_lines(root, file, names):
    """{line number: code} for lines that these checks run."""
    lines, inside = functions((root / FW_DIR / file).read_text(), names)
    usable, skipping = {}, None
    for i in inside:
        code = re.split(r"/\*|//", lines[i])[0].rstrip()
        if skipping:
            skipping = None if code == skipping else skipping
            continue
        if code.startswith("#ifdef"):
            skipping = "#endif"
        elif code.strip() == "if (vnsb_en) {":
            skipping = code[:len(code) - len(code.lstrip())] + "}"
        if not (skipping or not code.strip() or code.strip().startswith(("case", "default", "#")) or OTHER_MODE.search(code)):
            usable[i] = code
    return lines, usable


def mistakes(root):
    out = []
    for file, names in SCOPE.items():
        lines, usable = usable_lines(root, file, names)
        for i, code in usable.items():
            for kind, rules in OPERATORS.items():
                for pattern, new in rules:
                    for m in re.finditer(pattern, code):
                        changed = code[:m.start()] + (new(m) if callable(new) else new) + code[m.end():]
                        out.append({"file": file, "line": i + 1, "kind": kind, "old": code.strip(), "new": changed.strip() or "(removed)", "text": changed})
    unique = {(m["file"], m["line"], m["new"]): m for m in out}.values()
    for m in unique:
        key = f"{m['file']}:{m['line']}:{m['new']}"
        m["id"] = hashlib.sha256(key.encode()).hexdigest()[:10]
        m["half"] = "tune" if int(m["id"], 16) % 2 else "final"
    return list(unique)


def tools(root, file):
    """Everything clang's warnings and static analyzer say about one file, without line numbers."""
    fw = root / FW_DIR
    inc = [HERE / "stubs", *[fw / p for p in ("App/Config", "App/Functions/Inc", "App/Inc", "App/Inc/DVT", "App/Bsp/Inc", "Core/Inc")]]
    base = ["clang", "-std=gnu11", "-fno-color-diagnostics", *(["-D_Float64=double"] if sys.platform == "darwin" else []), *[f"-I{i}" for i in inc]]
    said, ok = [], True
    for flags in (["-Wall", "-Wextra", "-O2", "-c", "-o", "/dev/null"], ["--analyze", "--analyzer-output", "text"]):
        r = subprocess.run([*base, *flags, str(fw / file)], capture_output=True, text=True)
        ok &= r.returncode == 0
        said += re.findall(r"warning: (.*)", r.stderr)
    return ok, sorted(said)


def try_one(m, clean, quiet, same):
    with tempfile.TemporaryDirectory(prefix="plant-") as d:
        root = pathlib.Path(d)
        shutil.copytree(clean, root, dirs_exist_ok=True)
        path = root / FW_DIR / m["file"]
        lines = path.read_text().split("\n")
        for i, text in m.get("edits", {m["line"] - 1: m.get("text")}).items():
            lines[i] = text
        path.write_text("\n".join(lines))
        ok, said = tools(root, m["file"])
        if not ok:
            return {**m, "result": "does not compile"}
        env = {**os.environ, "OPENNERVE_FW": str(root), "TMPDIR": d}
        proc = subprocess.Popen([sys.executable, str(HERE / "rules.py")], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, env=env)
        try:
            text, _ = proc.communicate(timeout=240)
            how = "" if proc.returncode in (0, 1) and len(text.splitlines()) == 16 else "crash"
        except subprocess.TimeoutExpired:
            proc.kill()
            text, how = proc.communicate()[0], "hang"
        noticed = [k for x in text.splitlines() for k, v in json.loads(x).items() if v] + ([how] if how else [])
        changed = "yes"
        if not noticed:
            r = subprocess.run([sys.executable, str(HERE / "rules.py"), "fingerprint"], capture_output=True, text=True, env=env, timeout=240)
            changed = "no" if r.stdout == same else "yes"
        return {**m, "result": "caught" if noticed else "missed", "noticed_by": " ".join(noticed), "changes_behaviour": changed, "tools": "caught" if said != quiet[m["file"]] else "missed"}


if __name__ == "__main__":
    half = sys.argv[1]
    with tempfile.TemporaryDirectory(prefix="clean-") as d:
        clean = fixes.make_copy(d)
        every = new_mistakes(clean) if half == "new" else mistakes(clean)
        todo = [m for m in every if m["half"] == half]
        if sys.argv[2:] == ["list"]:
            print(collections.Counter(m["kind"] for m in todo))
            sys.exit()
        if len(sys.argv) > 2:
            todo = todo[::int(sys.argv[2])]
        print(f"{len(every)} mistakes, {len(todo)} in this run", flush=True)
        quiet = {f: tools(clean, f)[1] for f in SCOPE}
        same = {subprocess.run([sys.executable, str(HERE / "rules.py"), "fingerprint"], capture_output=True, text=True,
                               env={**os.environ, "OPENNERVE_FW": str(clean)}).stdout for _ in range(3)}
        assert len(same) == 1, "fingerprint is not repeatable"
        same = same.pop()
        with concurrent.futures.ThreadPoolExecutor(10) as pool:
            done = list(pool.map(lambda m: try_one(m, clean, quiet, same), todo))
    out = HERE.parent / "results" / f"planted_{half}.csv"
    out.parent.mkdir(exist_ok=True)
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, ["id", "file", "line", "kind", "old", "new", "result", "noticed_by", "changes_behaviour", "tools"], extrasaction="ignore", restval="")
        w.writeheader()
        w.writerows(done)
    ran = [m for m in done if m["result"] != "does not compile"]
    real = [m for m in ran if m["changes_behaviour"] == "yes"]
    for who in ("result", "tools"):
        print(who, "caught", sum(m[who] == "caught" for m in ran), "of", len(ran), "planted;", sum(m[who] == "caught" for m in real), "of", len(real), "that change behaviour")
