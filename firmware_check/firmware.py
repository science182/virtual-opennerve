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
_built, _spare = {}, {}


def build(harness="harness.c", sources=SOURCES, extra=()):
    out = pathlib.Path(tempfile.mkdtemp(prefix="vnerve-")) / "firmware.so"
    inc = [HERE / "stubs", FW / "App/Config", FW / "App/Functions/Inc", FW / "App/Inc", FW / "App/Inc/DVT",
           FW / "App/Bsp/Inc", FW / "Core/Inc"]
    subprocess.run(["cc", "-std=gnu11", "-shared", "-fPIC", "-g", "-w", *(["-DFW_SHARED"] if sys.platform == "darwin" else []),
                    *(["-D_Float64=double"] if sys.platform == "darwin" else []), *extra, *[f"-I{i}" for i in inc],
                    str(HERE / harness), *[str(FW / "App" / s) for s in sources], "-lm", "-o", str(out)], check=True)
    return out


class _Library:
    """A private copy of the compiled firmware that nothing else is using, with all of its variables at their start values.

    On macOS, loading a new file is slow, so finished copies stay loaded and are reset. Elsewhere each one is a new file.
    """

    def __init__(self, harness, sources):
        if harness not in _built:
            _built[harness], _spare[harness] = build(harness, sources), []
        self._spare = _spare[harness]
        if self._spare:
            self.lib, self._start = self._spare.pop()
            self.lib.fw_restore(self._start)
        else:
            with tempfile.TemporaryDirectory() as d:
                self.lib = ctypes.CDLL(shutil.copy(_built[harness], d))
            if sys.platform == "darwin":
                self.lib.fw_save.restype, self.lib.fw_restore.argtypes = ctypes.c_void_p, [ctypes.c_void_p]
                self._start = self.lib.fw_save()

    def __del__(self):
        if getattr(self, "_start", None):
            self._spare.append((self.lib, self._start))


class Firmware(_Library):
    """The firmware's login, settings and connected-mode command code."""

    def __init__(self):
        super().__init__("harness.c", SOURCES)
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


class Stimulator(_Library):
    """The firmware's therapy-start and pulse code. Rows: time (us), CH1, CH2, CH3, CH4, enclosure, DAC (mV)."""

    def __init__(self, **settings):
        super().__init__("stim_harness.c", STIM_SOURCES)
        self.lib.st_history.restype = ctypes.c_uint64
        self.lib.st_open_mv.argtypes = [ctypes.c_double]
        self.lib.st_set.argtypes = [ctypes.c_char_p, ctypes.c_double]
        self.lib.st_impedance.argtypes, self.lib.st_impedance.restype = [ctypes.c_double], ctypes.c_double
        self.lib.st_impedance_then_therapy.argtypes = [ctypes.c_double]
        self.lib.st_impedance_then_therapy.restype = self.lib.st_stop.restype = ctypes.c_bool
        self.lib.st_get.argtypes, self.lib.st_get.restype = [ctypes.c_char_p], ctypes.c_double
        for key, (_, _, default, _) in VALUES.items():
            self.set(key, settings.get(key, default))

    def set(self, key, value):
        self.lib.st_set(key.encode(), value)

    def run(self, half_periods):
        """Array [half period, 0 = during pulse / 1 = after pulse, column], or None if refused."""
        out = np.zeros((half_periods, 2, 7))
        started = self.lib.st_run(half_periods, out.ctypes.data_as(ctypes.POINTER(ctypes.c_double)))
        return out if started else None

    def impedance(self, ohm, open_mv=4200):
        """What the firmware reports for an ideal resistor. open_mv: voltage of the source when current has no path."""
        self.lib.st_open_mv(open_mv)
        return self.lib.st_impedance(ohm)

    def therapy_starts_after_impedance_test(self, ohm):
        return self.lib.st_impedance_then_therapy(ohm)

    def get(self, key):
        return self.lib.st_get(key.encode())

    def timer(self):
        """(period, pulse end, electrode set-up time) in us."""
        t = (ctypes.c_double * 3)()
        self.lib.st_timer(t)
        return tuple(t)

    def stop(self):
        """Stops therapy. Returns (timer still running, electrode row)."""
        row = (ctypes.c_double * 7)()
        return self.lib.st_stop(row), np.array(row)

    def still_on(self):
        """How many supplies, switches, sources and timers are on."""
        return self.lib.st_still_on()

    def facts(self):
        f = (ctypes.c_double * 14)()
        self.lib.st_facts(f)
        return dict(zip(("switched_live", "supply_v", "starts_logged", "stops_logged", "impedances_logged", "source2_used", "wrong_electrode",
                         "longest_gap_ms", "settle_ms", "step_ms", "connected_unready", "connected_live", "output_b_used", "highs_logged"), f))

    def history(self):
        return self.lib.st_history()
