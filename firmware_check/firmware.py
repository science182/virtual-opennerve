"""Builds the IPG's unmodified command code for this computer and lets Python talk to it."""
import ctypes
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

import numpy as np

from vnerve.parameters import VALUES

HERE = pathlib.Path(__file__).parent
REPO = pathlib.Path(os.environ.get("OPENNERVE_FW", HERE.parent.parent / "OpenNerve-Implantable-Pulse-Generator"))
FW = REPO / "Gen2 PCBA/FW-MCU-H2/FW-NIH-MCU-H2"
SOURCES = ["Functions/Src/app_func_command.c", "Functions/Src/app_func_parameter.c",
           "Src/app_mode_ble_active.c", "Src/app_mode_ble_connection.c"]
STIM_SOURCES = ["Functions/Src/app_func_stimulation.c", "Src/app_mode_therapy_session.c",
                "Functions/Src/app_func_measurement.c", "Src/app_mode_impedance_test.c"]
_built = {}


def build(harness="harness.c", sources=SOURCES, extra=()):
    out = pathlib.Path(tempfile.mkdtemp(prefix="vnerve-")) / "firmware.so"
    inc = [HERE / "stubs", FW / "App/Config", FW / "App/Functions/Inc", FW / "App/Inc", FW / "App/Inc/DVT",
           FW / "App/Bsp/Inc", FW / "Core/Inc"]
    subprocess.run(["cc", "-std=gnu11", "-shared", "-fPIC", "-g", "-w",
                    *(["-D_Float64=double"] if sys.platform == "darwin" else []), *extra, *[f"-I{i}" for i in inc],
                    str(HERE / harness), *[str(FW / "App" / s) for s in sources], "-lm", "-o", str(out)], check=True)
    return out


def load(harness, sources):
    """A fresh copy each time, because the C code keeps global state."""
    if harness not in _built:
        _built[harness] = build(harness, sources)
    with tempfile.TemporaryDirectory() as d:
        return ctypes.CDLL(shutil.copy(_built[harness], d))


class Firmware:
    """The firmware's login, settings and connected-mode command code."""

    def __init__(self):
        self.lib = load("harness.c", SOURCES)
        self.lib.fw_init()

    def set(self, admin_ok=True, therapy_ok=True):
        self.lib.fw_set(ctypes.c_bool(admin_ok), ctypes.c_bool(therapy_ok))

    def handle(self, frame):
        tx = ctypes.create_string_buffer(512)
        n = self.lib.fw_command(bytes(frame), len(frame), tx)
        return tx.raw[:n]

    def stream(self, n):
        tx = ctypes.create_string_buffer(256 * n)
        size = self.lib.fw_stream(n, tx)
        return tx.raw[:size]


class Stimulator:
    """The firmware's therapy-start and pulse code. Rows: time (us), CH1, CH2, CH3, CH4, enclosure, DAC (mV)."""

    def __init__(self, **settings):
        self.lib = load("stim_harness.c", STIM_SOURCES)
        self.lib.st_set.argtypes = [ctypes.c_char_p, ctypes.c_double]
        self.lib.st_impedance.argtypes, self.lib.st_impedance.restype = [ctypes.c_double], ctypes.c_double
        self.lib.st_impedance_then_therapy.argtypes = [ctypes.c_double]
        self.lib.st_impedance_then_therapy.restype = ctypes.c_bool
        for key, (_, _, default, _) in VALUES.items():
            self.lib.st_set(key.encode(), settings.get(key, default))

    def run(self, half_periods):
        """Array [half period, 0 = during pulse / 1 = after pulse, column], or None if refused."""
        out = np.zeros((half_periods, 2, 7))
        started = self.lib.st_run(half_periods, out.ctypes.data_as(ctypes.POINTER(ctypes.c_double)))
        return out if started else None

    def impedance(self, ohm):
        """What the firmware reports for an ideal resistor of this size."""
        return self.lib.st_impedance(ohm)

    def therapy_starts_after_impedance_test(self, ohm):
        return self.lib.st_impedance_then_therapy(ohm)
