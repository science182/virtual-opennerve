"""Reproduces the stimulation, ramp and log results. Run: python firmware_check/study.py"""
import csv
import itertools
import pathlib
import subprocess
import sys
import tempfile

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
from firmware import FW, HERE, Stimulator                                           # noqa: E402

NAMES = ["CH1", "CH2", "CH3", "CH4", "ENCL"]


def drive(row):
    """Electrodes as (sources, sinks) if current has a path, else None."""
    e = row[1:6]
    src, snk = tuple(np.flatnonzero(e > 0)), tuple(np.flatnonzero(e < 0))
    return (src, snk) if src and snk else None


def electrode_pairs():
    out = []
    for anode, cathode in itertools.product(range(1, 6), repeat=2):
        r = Stimulator(SP09=cathode, SP10=anode, SP05=0, SP06=0).run(8)
        if r is None:
            kind = "refused"
        else:
            first, second = drive(r[2, 0]), drive(r[3, 0])          # one full cycle, past the start-up pulse
            kind = ("no current path" if not first and not second else
                    "two phases" if first and second and first == second[::-1] else
                    "one phase" if bool(first) != bool(second) else "other")
        out.append((NAMES[anode - 1], NAMES[cathode - 1], kind))
    return out


def ramps(on=10, hz=5):
    """Largest one-step fall in amplitude, as a share of full, for each ramp-up / ramp-down setting."""
    out = []
    for up, down in itertools.product(range(0, 11), range(1, 11)):
        r = Stimulator(SP05=up, SP06=down, SP07=on, SP08=30, SP04=hz).run(int(2 * hz * (on + 5)))
        mv = np.maximum(r[:, 1, 6], 0)
        out.append((up, down, float(-np.diff(mv).min() / mv.max())))
    return out


def impedance():
    """Reported impedance of a 1000 ohm resistor if the unloaded source rises to its supply, or stays at zero,
    and whether therapy still starts after the scheduled test finds a dead short."""
    out = []
    for anode, cathode in itertools.permutations(range(1, 6), 2):
        make = lambda: Stimulator(SP09=cathode, SP10=anode)
        out.append((NAMES[anode - 1], NAMES[cathode - 1], round(make().impedance(1000)), round(make().impedance(1000, open_mv=0)),
                    make().therapy_starts_after_impedance_test(0)))
    return out


def log_overflow():
    exe = pathlib.Path(tempfile.mkdtemp()) / "log"
    inc = [HERE / "stubs", *[FW / p for p in ("App/Config", "App/Functions/Inc", "App/Inc", "App/Inc/DVT", "App/Bsp/Inc", "Core/Inc")]]
    subprocess.run(["cc", "-std=gnu11", "-g", "-w", "-fsanitize=address", *(["-D_Float64=double"] if sys.platform == "darwin" else []),
                    *[f"-I{i}" for i in inc], str(HERE / "log_main.c"), str(FW / "App/Functions/Src/app_func_logs.c"), "-o", str(exe)], check=True)
    return subprocess.run([exe], capture_output=True, text=True).stderr


if __name__ == "__main__":
    pairs = electrode_pairs()
    for kind in sorted({k for *_, k in pairs}):
        print(f"{kind:16}", ", ".join(f"{a}+/{c}-" for a, c, k in pairs if k == kind))
    ramp = ramps()
    bad = [x for x in ramp if x[2] > 0.2]
    print(f"\nramps: {len(bad)} of {len(ramp)} settings fall by more than 20% of full in one step")
    print("  worst step when up+down <= train-on:", round(max(x[2] for x in ramp if x[0] + x[1] <= 10), 2))
    print("  all of the large falls have up+down > train-on:", all(u + d > 10 for u, d, _ in bad))
    print("  examples (up, down, biggest fall):", [(u, d, round(v, 2)) for u, d, v in sorted(bad, key=lambda x: -x[2])[:5]])
    imp = impedance()
    print("\nideal 1000 ohm resistor reads (source rises to supply / stays at zero); therapy starts after a dead short?")
    for value in sorted({x[2:] for x in imp}):
        print(f"  {value[0]} / {value[1]} ohm, starts after short: {value[2]}:", ", ".join(f"{x[0]}+/{x[1]}-" for x in imp if x[2:] == value))
    print("\nlog entry under AddressSanitizer:")
    print("\n".join(l for l in log_overflow().splitlines() if "ERROR" in l or "WRITE" in l or "app_func_logs.c" in l or "<==" in l)[:900])
    res = HERE.parent / "results"
    res.mkdir(exist_ok=True)
    for name, head, rows in (("electrode_pairs", ("anode", "cathode", "result"), pairs), ("impedance", ("anode", "cathode", "reads_if_source_rises", "reads_if_source_stays_at_zero", "therapy_starts_after_short"), imp), ("ramps", ("up_s", "down_s", "largest_step_fall"), ramp)):
        with open(res / f"{name}.csv", "w", newline="") as f:
            csv.writer(f).writerows([head, *rows])
