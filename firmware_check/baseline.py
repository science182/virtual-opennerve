"""Baseline: what do ordinary compiler warnings and clang's static analyzer say about the same firmware files?"""
import collections
import pathlib
import re
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
from firmware import FW, HERE                                                       # noqa: E402

FILES = ["Functions/Src/app_func_command.c", "Functions/Src/app_func_parameter.c", "Functions/Src/app_func_logs.c",
         "Functions/Src/app_func_stimulation.c", "Functions/Src/app_func_measurement.c", "Src/app_mode_ble_active.c",
         "Src/app_mode_ble_connection.c", "Src/app_mode_therapy_session.c", "Src/app_mode_impedance_test.c"]
INC = [HERE / "stubs", *[FW / p for p in ("App/Config", "App/Functions/Inc", "App/Inc", "App/Inc/DVT", "App/Bsp/Inc", "Core/Inc")]]
BASE = ["clang", "-std=gnu11", "-fno-color-diagnostics", *(["-D_Float64=double"] if sys.platform == "darwin" else []), *[f"-I{i}" for i in INC]]

for name, flags in (("warnings: -Wall -Wextra", ["-Wall", "-Wextra", "-O2", "-c", "-o", "/dev/null"]),
                    ("static analyzer: clang --analyze", ["--analyze", "--analyzer-output", "text"])):
    seen = collections.OrderedDict()
    for f in FILES:
        r = subprocess.run([*BASE, *flags, str(FW / "App" / f)], capture_output=True, text=True)
        if r.returncode:
            print("FAILED", f, r.stderr[:300])
        for m in re.finditer(r"App/(\S+?\.c):(\d+):\d+: warning: (.*)", r.stderr):
            seen[m.groups()] = None
    print(f"\n== {name}: {len(seen)} reports")
    for file, line, text in seen:
        print(f"  {file.split('/')[-1]}:{line} {text}")
