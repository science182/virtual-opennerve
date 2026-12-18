"""Runs the unmodified pulse code of two other open-source stimulators (both from Rice University) on this computer."""
import ctypes
import os
import pathlib
import shutil
import subprocess
import tempfile

import numpy as np

HERE = pathlib.Path(__file__).parent
SOURCES = pathlib.Path(os.environ.get("OTHER_DEVICES", HERE.parent.parent / "second-device"))
RODENT = SOURCES / "RodentDBS/Firmware/FirmwareCode"
MINI = SOURCES / "MiniStiMo-Firmware/StiMo.cydsn"
_built = {}


def _fresh(harness, folder, files):
    """A newly loaded copy of the firmware, like a device that has just been switched on."""
    key = harness, folder
    if key not in _built:
        out = pathlib.Path(tempfile.mkdtemp()) / "device.so"
        # gnu89: the firmware uses "inline" the way older C compilers define it
        subprocess.run(["cc", "-std=gnu11", "-fgnu89-inline", "-w", "-shared", "-fPIC", "-g", "-Dmain=fw_main", f"-I{HERE / 'stubs'}", f"-I{folder}",
                        str(HERE / harness), *[str(folder / f) for f in files], "-o", str(out)], check=True)
        _built[key] = out
    with tempfile.TemporaryDirectory() as d:
        return ctypes.CDLL(shutil.copy(_built[key], pathlib.Path(d) / "device.so"))


def _ptr(a):
    return a.ctypes.data_as(ctypes.POINTER(ctypes.c_double))


def rodent(seconds, updates, folder=RODENT):
    """updates: (time us, enabled, period us, amplitude setting, width us, jitter). Returns rows: time, pins, setting."""
    lib = _fresh("rodent_harness.c", folder, ["Main.c", "SwitchMatrix.c", "CurrentSource.c"])
    plan, out = np.array(updates, float), np.zeros((200000, 3))
    n = lib.rd_run(ctypes.c_double(seconds * 1e6), _ptr(plan), len(plan), _ptr(out), len(out))
    assert n < len(out)
    return out[:n]


def rodent_phases(rows):
    """(start us, length us, direction) of each time current flows. +1 forward, -1 reverse."""
    way = {0b1100: 1, 0b0011: -1}                     # pins: OUT1=1, IN2=2, OUT2=4, IN1=8
    edges, phases = [(t, way.get(int(p), 0)) for t, p, _ in rows], []
    for (t, d) in edges:
        if phases and phases[-1][2] == d:
            continue
        if phases:
            phases[-1][1] = t - phases[-1][0]
        phases.append([t, np.nan, d])
    return np.array([p for p in phases if p[2] and p[1] == p[1]]).reshape(-1, 3)


def ministimo(seconds, writes=(), flash=None, folder=MINI):
    """writes: (time us, 'period' | 'current' | 'id', value). Returns (rows, flash, what a phone reads back)."""
    lib = _fresh("ministimo_harness.c", folder, ["main.c"])
    plan = np.array([(t, {"period": 1, "current": 2, "id": 3}[k], v) for t, k, v in writes], float).reshape(-1, 3)
    flash, shown, out = np.zeros(512, np.uint8) if flash is None else flash.copy(), np.zeros((6, 4), np.uint8), np.zeros((200000, 4))
    n = lib.ms_run(ctypes.c_double(seconds * 1e6), _ptr(plan), len(plan), ctypes.c_void_p(flash.ctypes.data), ctypes.c_void_p(shown.ctypes.data), _ptr(out), len(out))
    return out[:n], flash, {"period": int(shown[1, 0]) + 256 * int(shown[1, 1]), "current": int(shown[2, 0]), "id": int(shown[3, 0])}
