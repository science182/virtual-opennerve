"""Build and run the unmodified Pulse Pal 3 firmware on the simulated board in core/.

The Arduino build joins a sketch's .ino files (main file first, then the others in name order) and declares every
function before the first definition. This does the same, after the preprocessor has picked the Pulse Pal 3 code.
"""
import os, pathlib, re, shutil, subprocess, sys, tempfile, hashlib

HERE = pathlib.Path(__file__).resolve().parent
FW = pathlib.Path(os.environ.get("PULSEPAL_FW", HERE.parents[2] / "second-device/PulsePal-Firmware")) / "PulsePal"
CXX = ["c++", "-std=gnu++17", "-g", "-O1", "-w", "-fsanitize=address", "-fno-omit-frame-pointer", "-funsigned-char"]
MARK = "int vnerve_sketch_begins;"


def _top_level_functions(code):
    """Signatures of the functions defined at brace depth 0, and where the first one starts."""
    out, depth, i, start, first = [], 0, 0, 0, None
    n = len(code)
    while i < n:
        c = code[i]
        if c in "\"'":
            q = c; i += 1
            while i < n and code[i] != q:
                i += 2 if code[i] == "\\" else 1
        elif code.startswith("//", i):
            i = code.find("\n", i)
        elif code.startswith("/*", i):
            i = code.find("*/", i) + 1
        elif c == "{":
            if depth == 0:
                head = code[start:i].strip()
                if re.search(r"\)\s*(const)?\s*$", head) and not re.match(r"(struct|class|enum|union|namespace|extern)\b", head) and "=" not in head.split("(")[0]:
                    out.append(head)
                    if first is None:
                        first = start
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                start = i + 1
        elif c == ";" and depth == 0:
            start = i + 1
        elif c == "\n" and depth == 0 and code[start:i].lstrip().startswith("#"):
            start = i + 1
        i += 1
    return out, first


def _safe_point(code, limit):
    """The start of the last line before limit that is outside every brace and #if block."""
    braces = pp = 0; best = 0; i = 0; line_start = True
    while i < limit:
        if line_start and braces == 0 and pp == 0 and code[i] not in " \t\n#":
            best = i
        if line_start:
            m = re.match(r"[ \t]*#[ \t]*(if|ifdef|ifndef|endif)\b", code[i:i + 40])
            if m:
                pp += -1 if m.group(1) == "endif" else 1
        line_start = False
        c = code[i]
        if c in "\"'":
            q = c; i += 1
            while i < limit and code[i] != q:
                i += 2 if code[i] == "\\" else 1
        elif code.startswith("//", i):
            i = code.find("\n", i) - 1
        elif code.startswith("/*", i):
            i = code.find("*/", i) + 1
        elif c == "{": braces += 1
        elif c == "}": braces -= 1
        elif c == "\n": line_start = True
        i += 1
    return best


def build(fw=FW, out=None):
    fw = pathlib.Path(fw)
    names = sorted(p.name for p in fw.glob("*.ino"))
    main = fw.name + ".ino"
    order = [main] + [x for x in names if x != main]
    key = hashlib.sha256(b"".join((fw / x).read_bytes() for x in order) + (HERE / "core/core.cpp").read_bytes()
                         + (HERE / "core/Arduino.h").read_bytes()).hexdigest()[:16]
    out = pathlib.Path(out or tempfile.gettempdir()) / f"pulsepal-{key}"
    if (out / "pulsepal").exists():
        return out / "pulsepal"
    out.mkdir(parents=True, exist_ok=True)
    src = out / "src"
    shutil.copytree(fw, src, dirs_exist_ok=True)
    # The screen library is replaced by core/'s U8G2, which records the characters it is asked to draw.
    joined = MARK + "\n" + "".join(f'#line 1 "{x}"\n' + (fw / x).read_text() + "\n" for x in order)
    # The one change to the firmware's text: the Cortex-M7's barrier instruction "dsb" becomes the
    # compiler's own full memory barrier, because the ARM spelling only assembles on some computers
    assert joined.count('asm volatile("dsb")') == 1
    joined = joined.replace('asm volatile("dsb")', "__sync_synchronize()")
    (src / "sketch_joined.cpp").write_text(joined)
    pre = subprocess.run(["c++", "-std=gnu++17", "-E", "-P", "-I", str(HERE / "core"), str(src / "sketch_joined.cpp")],
                         capture_output=True, text=True, check=True).stdout
    k = pre.index(MARK)
    fname = lambda sig: re.search(r"(\w+)\s*\((?:[^()]|\([^()]*\))*\)\s*(?:const)?\s*$", sig).group(1)
    heads, _ = _top_level_functions(joined)
    mine = {fname(h) for h in heads}                    # functions the .ino files define (any #if branch)
    sigs = [x for x in _top_level_functions(pre[k:])[0] if fname(x) in mine]   # the ones the preprocessor kept
    keep = {fname(x) for x in sigs}
    protos = "".join(re.sub(r"\s+", " ", x) + ";\n" for x in sigs)
    first = min(joined.index(h) for h in heads if fname(h) in keep)
    at = _safe_point(joined, first)
    (src / "sketch.cpp").write_text(joined[:at] + protos + joined[at:])
    exe = out / "pulsepal"
    subprocess.run([*CXX, "-I", str(HERE / "core"), str(src / "sketch.cpp"), str(src / "LiquidCrystal_U8G2.cpp"),
                    str(HERE / "core/core.cpp"), "-o", str(exe)], check=True)
    return exe


def run(script, exe=None, timeout=30):
    exe = exe or build()
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
        f.write(script)
    try:
        r = subprocess.run([str(exe), f.name], capture_output=True, text=True, errors="replace", timeout=timeout)   # a planted mistake can put any byte on the screen
    finally:
        os.unlink(f.name)
    return r


if __name__ == "__main__":
    print(build())
