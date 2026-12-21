"""Draws the figures from fresh runs and results/planted_*.csv. Run: python firmware_check/figures.py"""
import csv
import json
import os
import pathlib
import subprocess
import sys
import tempfile

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt                                                     # noqa: E402

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
from firmware import HERE, REPO                                                     # noqa: E402
import fixes                                                                        # noqa: E402
from rules import dac_mv                                                             # noqa: E402

BLUE, ORANGE, INK, SOFT, GRID = "#257de0", "#f47230", "#191919", "#666666", "#e6e6e6"
OUT = HERE.parent / "figures"
plt.rcParams.update({"font.family": "sans-serif", "font.size": 10, "text.color": INK, "axes.labelcolor": SOFT, "xtick.color": SOFT,
                     "ytick.color": SOFT, "axes.edgecolor": GRID, "axes.spines.top": False, "axes.spines.right": False, "axes.titlelocation": "left",
                     "axes.titlesize": 10, "savefig.dpi": 200, "savefig.bbox": "tight"})


def run(root, code):
    """Runs a few lines against one firmware folder and returns `out`."""
    head = "import sys, json; sys.path[:0] = ['firmware_check', '.']\nfrom firmware import Stimulator\n"
    r = subprocess.run([sys.executable, "-c", head + code + "\nprint(json.dumps(out))"], capture_output=True, text=True, check=True,
                       cwd=HERE.parent, env={**os.environ, "OPENNERVE_FW": str(root)})
    return json.loads(r.stdout)


def pulses(roots):
    code = """
out = {}
for a, c in ((2, 1), (1, 3)):
    s = Stimulator(SP10=a, SP09=c, SP04=500, SP03=500, SP05=0, SP06=0)
    r = s.run(8)
    path = [bool((x[1:6] > 0).any() and (x[1:6] < 0).any()) for x in r[:, 0]]
    out[f"{a}{c}"] = [[(1 if x[a] > 0 else -1) if ok else 0 for x, ok in zip(r[:, 0], path)], s.timer()]
"""
    fig, axes = plt.subplots(2, 2, figsize=(8, 3.8), sharex=True, sharey=True)
    for col, (name, root) in enumerate(roots):
        data = run(root, code)
        for row, (key, label) in enumerate((("21", "CH2 and CH1 (same bus)"), ("13", "CH1 and CH3 (different buses)"))):
            ax, (sign, (period, width, _)) = axes[row, col], data[key]
            t, y = [0], [0]
            for i, v in enumerate(sign[2:]):
                t += [i * period / 1000, i * period / 1000, (i * period + width) / 1000, (i * period + width) / 1000]
                y += [0, v, v, 0]
            ax.axhline(0, color=GRID, lw=1)
            ax.plot(t + [6], y + [0], color=BLUE, lw=2)
            ax.set_title(f"{name}: {label}")
            ax.set_yticks([-1, 0, 1], ["reverse", "off", "forward"])
            ax.set_ylim(-1.35, 1.35)
            ax.spines["left"].set_visible(False)
            ax.tick_params(length=0)
    for ax in axes[1]:
        ax.set_xlabel("time (ms)")
    fig.suptitle("On different buses, the reverse pulse never happens", x=0.01, ha="left", fontsize=12, fontweight="bold")
    fig.text(0.01, -0.04, "Current direction from the firmware run in software, 500 Hz, 500 us pulses. Not measured on a device.", color=SOFT, fontsize=8)
    fig.tight_layout()
    fig.savefig(OUT / "1_pulses.png")


def ramp(roots):
    code = """
r = Stimulator(SP05=10, SP06=5, SP07=10, SP08=30, SP04=5).run(120)
out = [float(x) for x in r[:, 1, 6]]
"""
    fig, ax = plt.subplots(figsize=(6.5, 3))
    for (name, root), color in zip(roots, (BLUE, ORANGE)):
        mv = np.array(run(root, code))
        t = (np.arange(len(mv)) + 1) / 10
        ax.plot(t, 100 * mv / mv.max(), color=color, lw=2, label=f"{name} firmware")
    ax.set(xlabel="time (s)", ylabel="strength (% of full)", xlim=(0, 12), ylim=(0, 108))
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.tick_params(length=0)
    ax.legend(frameon=False, loc="upper left")
    ax.set_title("A long ramp-up cancels the ramp-down", fontsize=12, fontweight="bold")
    fig.text(0.01, -0.1, "Train on 10 s, ramp up 10 s, ramp down 5 s. Firmware run in software.", color=SOFT, fontsize=8)
    fig.savefig(OUT / "2_ramp.png")


def block(roots):
    code = """
from firmware import NerveBlock
r = NerveBlock(SP02=0.2, SP13=0.5, SP15=2, SP17=10, SP03=1000).run(12)
out = [[float(a), float(b)] for a, b in zip(r["t"], r["dac1"])]
"""
    grid = np.arange(0, 12, 0.01)
    mA = np.linspace(0.001, 3, 3000)
    mv = [dac_mv(x) for x in mA]
    fig, ax = plt.subplots(figsize=(6.5, 3.2))
    for (name, root), color in zip(roots, (BLUE, ORANGE)):
        t, v = np.array(run(root, code)).T
        v = v[np.searchsorted(t, grid * 1e6, "right") - 1]
        ax.plot(grid, np.where(v > 0, np.interp(v, mv, mA), 0), color=color, lw=2, label=f"{name} firmware")
    ax.axhline(0.5, color=SOFT, lw=1, ls="--")
    ax.text(11.95, 0.53, "pulse safety limit", ha="right", color=SOFT, fontsize=9)
    ax.set(xlabel="time (s)", ylabel="strength sent to pulse output (mA)", xlim=(0, 12), ylim=(0, 2.1))
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.tick_params(length=0)
    ax.legend(frameon=False, loc="upper center", ncols=2)
    ax.set_title("Nerve-block mode: pulses can get the sine wave's strength", fontsize=12, fontweight="bold")
    fig.text(0.01, -0.14, "Pulse set to 0.2 mA, 1000 us, 5 Hz. Sine set to 2 mA, 10 Hz. Pulses pause at 10 s.\nFirmware run in software with a modelled I2C link.", color=SOFT, fontsize=8)
    fig.savefig(OUT / "5_block.png")


def caught(which, title, note, name):
    wide = HERE.parent / "results/wide_fingerprint.csv"      # changes first judged 'no effect' that do change output at wider settings
    late = {x["id"] for x in csv.DictReader(open(wide)) if x["half"] == which and x["changes_at_wide_settings"] == "yes"} if wide.exists() else set()
    rows = [x for x in csv.DictReader(open(HERE.parent / f"results/planted_{which}.csv")) if x["result"] != "does not compile" and (x["changes_behaviour"] == "yes" or x["id"] in late)]
    strict = {(x["file"], x["line"], x["new"]): x["strict"] for x in csv.DictReader(open(HERE.parent / "results/stronger_tools.csv")) if x["set"] == f"OpenNerve {which}"}
    for x in rows: x["strict"] = strict[x["file"], x["line"], x["new"]]
    kinds = sorted({x["kind"] for x in rows}, key=lambda k: np.mean([x["result"] == "caught" for x in rows if x["kind"] == k]))
    groups = [(k, [x for x in rows if x["kind"] == k]) for k in kinds] + [("ALL", rows)]
    fig, ax = plt.subplots(figsize=(7, 4.2))
    for i, (kind, g) in enumerate(groups):
        for field, color, dy, label in (("result", BLUE, 0.19, "safety rules"), ("strict", ORANGE, -0.19, "clang, nearly every check on")):
            n = sum(x[field] == "caught" for x in g)
            ax.barh(i + dy, 100 * n / len(g), 0.34, color=color, label=label if i == 0 else None)
            ax.text(100 * n / len(g) + 1, i + dy, f"{100 * n / len(g):.0f}%", va="center", fontsize=9, fontweight="bold" if kind == "ALL" else None)
    ax.set_yticks(range(len(groups)), [f"{k if k != 'ALL' else 'all'} ({len(g)})" for k, g in groups])
    ax.set_xlim(0, 112)
    ax.set_xticks([0, 25, 50, 75, 100], ["0%", "25%", "50%", "75%", "100%"])
    ax.tick_params(length=0)
    ax.grid(axis="x", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.spines["left"].set_visible(False)
    ax.legend(frameon=False, loc="upper left", bbox_to_anchor=(0, -0.08), ncols=2)
    ax.set_title(title, fontsize=12, fontweight="bold")
    fig.text(0.01, -0.07, f"{len(rows)} {note}", color=SOFT, fontsize=8)
    fig.savefig(OUT / f"{name}.png")


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as d:
        roots = (("Original", REPO), ("Fixed", fixes.make_copy(d)))
        pulses(roots)
        ramp(roots)
    with tempfile.TemporaryDirectory() as d:
        block((("Original", REPO), ("Fixed", fixes.make_copy(d, [*fixes.FIXES, *fixes.BLOCK_FIXES]))))
    caught("final", "Planted mistakes caught, by type of mistake",
           "held-out mistakes that change what the firmware does, scored once after the rules were frozen.", "3_caught")
    caught("new", "New types of mistake caught",
           "mistakes of types not used before, scored once after the rules were frozen.", "4_caught_new")
