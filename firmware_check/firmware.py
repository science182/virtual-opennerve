"""Builds the IPG's unmodified command code for this computer and lets Python talk to it."""
import ctypes
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).parent
REPO = pathlib.Path(os.environ.get("OPENNERVE_FW", HERE.parent.parent / "OpenNerve-Implantable-Pulse-Generator"))
FW = REPO / "Gen2 PCBA/FW-MCU-H2/FW-NIH-MCU-H2"
SOURCES = ["Functions/Src/app_func_command.c", "Functions/Src/app_func_parameter.c",
           "Src/app_mode_ble_active.c", "Src/app_mode_ble_connection.c"]
_built = None


def build(extra=()):
    out = pathlib.Path(tempfile.mkdtemp(prefix="vnerve-")) / "firmware.so"
    inc = [HERE / "stubs", FW / "App/Config", FW / "App/Functions/Inc", FW / "App/Inc", FW / "App/Inc/DVT",
           FW / "App/Bsp/Inc", FW / "Core/Inc"]
    subprocess.run(["cc", "-std=gnu11", "-shared", "-fPIC", "-g", "-w",
                    *(["-D_Float64=double"] if sys.platform == "darwin" else []), *extra, *[f"-I{i}" for i in inc],
                    str(HERE / "harness.c"), *[str(FW / "App" / s) for s in SOURCES], "-lm", "-o", str(out)], check=True)
    return out


class Firmware:
    """A fresh copy of the firmware's command code (its own copy, because the C code keeps global state)."""

    def __init__(self):
        global _built
        _built = _built or build()
        self._dir = tempfile.TemporaryDirectory()
        self.lib = ctypes.CDLL(shutil.copy(_built, self._dir.name))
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
