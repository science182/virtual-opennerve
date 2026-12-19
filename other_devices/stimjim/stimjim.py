"""Runs Stimjim's unmodified RP2354B firmware in the simulator (harness.c) and checks the rules frozen in
../STIMJIM_RULES_FROZEN.md before the code was read."""
import os, pathlib, random, subprocess, tempfile
HERE = pathlib.Path(__file__).resolve().parent
FW = pathlib.Path(os.environ.get("STIMJIM_FW", HERE.parents[2] / "second-device/stimjim/firmware"))
UA, MV = 2 * 5.0 * 1e6 / 1500 / 65536, 2 * 5.0 * 1e3 * 3 / 65536      # per DAC code, from board/stimjim_rp2354b.h
OFF = (11, 8)                                                         # simulated zero-current codes
START = 4_000_000                                                     # us; boot and calibration are done by then
_exe = None


def build():
    global _exe
    if _exe: return _exe
    d = pathlib.Path(tempfile.mkdtemp())
    base = ["cc", "-std=gnu11", "-g", "-O1", "-w", "-fsanitize=address", f"-I{HERE/'sdk'}", f"-I{FW}", "-include", str(HERE/"sdk/fake_pico.h"),
            "-include", str(FW/"board/stimjim_rp2354b.h"), "-c"]
    objs = []
    for src, extra in [(HERE/"harness.c", []), (FW/"main.c", ["-Dmain=fw_main"]), (FW/"core1.c", []), (FW/"stimjim_context.c", []),
                       (FW/"dac.c", []), (FW/"adc.c", []), (FW/"pio_spi.c", ["-Dsection(x)=used"])]:   # Mach-O can't take ELF section names
        o = d / (src.stem + ".o"); subprocess.run([*base, *extra, str(src), "-o", str(o)], check=True); objs.append(str(o))
    _exe = d / "stimjim"
    subprocess.run(["cc", "-fsanitize=address", *objs, "-lm", "-lpthread", "-o", str(_exe)], check=True)
    return _exe


def run(events, after=20_000, slice_us=1):
    """events: (us after START, 'serial', text) or (us, 'edge', ch, 'rise'|'fall'). Returns stdout, rows, notes, exit code."""
    exe = build()
    with tempfile.TemporaryDirectory() as d:
        script = [f"end {START + max([e[0] for e in events] + [0]) + after}", f"slice {slice_us}"]
        for e in events:
            script.append(f"{START + e[0]} serial {e[2]}" if e[1] == "serial" else f"{START + e[0]} edge {e[2]} {e[3]}")
        (pathlib.Path(d)/"s").write_text("\n".join(script) + "\n")
        p = subprocess.run([str(exe), f"{d}/s", f"{d}/t"], capture_output=True, text=True, timeout=600)
        rows, notes = [], []
        for line in (pathlib.Path(d)/"t").read_text().splitlines():
            t, rest = line.split(" ", 1)
            if rest.startswith("#"): notes.append((float(t) - START, rest[2:]))
            else: rows.append((float(t) - START, *map(int, rest.split())))
        return p.stdout + p.stderr, rows, notes, p.returncode


def output(rows, ch, t):
    """What channel ch delivers at time t: (mode, uA or mV). Modes 2 and 3 deliver nothing."""
    r = [x for x in rows if x[0] <= t][-1]
    mode, code = r[1 + ch], r[3 + ch]
    return mode, (code - OFF[ch]) * UA if mode == 1 else code * MV if mode == 0 else 0.0


def segments(rows, ch, t0, t1):
    """(start, length, mode, value) of each constant stretch of channel ch's output between t0 and t1."""
    pts = sorted({t0, *[x[0] for x in rows if t0 < x[0] < t1]})
    out = []
    for a, b in zip(pts, pts[1:] + [t1]):
        v = output(rows, ch, a)
        if out and out[-1][2:] == v: out[-1][1] += b - a
        else: out.append([a, b - a, *v])
    return [s for s in out if s[1] > 0.05]
