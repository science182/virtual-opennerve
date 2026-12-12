"""A simulated Gen2 IPG. Follows app_mode_ble_active.c and app_mode_ble_connection.c, quirks included.

Simulation only: it never talks to a stimulator and is not a safety model of the device.
"""
import datetime as dt
import struct

import numpy as np

from . import protocol as p
from .parameters import RAW, VALUES

SAMPLES = 100
ADMIN = 0xFF
AUTH_LEN = 96 + 6 + 4           # signature and hash + firmware version + BLE ID


def synthetic_emg(t, stim_times, rng, line=350.0, noise=25.0, response=700.0):
    """Offset + 60 Hz mains + noise + a made-up biphasic response 2 ms after each pulse."""
    x = 1700 + line * np.sin(2 * np.pi * 60 * t) + rng.normal(0, noise, t.size)
    for s in stim_times:
        u = (t - s - 0.002) / 0.0008
        x += response * -u * np.exp(0.5 - u ** 2 / 2)
    return np.clip(np.rint(x), 0, 2552).astype("<u2")


class VirtualIPG:
    def __init__(self, seed=0, stim_hz=2.0, signal=synthetic_emg):
        self.rng = np.random.default_rng(seed)
        self.stim_hz, self.signal = stim_hz, signal
        self.accept_login = True
        self.fail_stim = False              # set True to make stim starts be refused
        self.authed = self.sensing = False
        self.stim_since = None
        self.now = 0.0                      # simulated seconds
        self.fs, self.serial = 6400.0, 0
        self.buffer = bytes(2 * SAMPLES)    # last samples; the reply to "start sensor" sends them again
        self.raw = dict(RAW)
        self.values = {k: v[2] for k, v in VALUES.items()}
        n = dt.datetime.now()
        self.clock = bytes([n.year % 100, n.month, n.day, n.hour, n.minute, n.second])
        self.clock_set = self.now
        self.commands = {                   # opcode: (allowed payload lengths, handler)
            p.SHUTDOWN: ({0}, self._end_session), p.REBOOT: ({0}, self._end_session),
            p.BLE_DISCONNECT: ({0}, self._ok),
            p.START_SCHEDULE: ({0, 1}, self._ok), p.STOP_SCHEDULE: ({0}, self._ok),
            p.START_STIM: ({0, 1}, self._start), p.STOP_STIM: ({0}, self._stop),
            p.IMPEDANCE: ({0}, lambda b: self._measure(struct.pack("<H", 1000))),
            p.BATTERY: ({0}, lambda b: self._measure(struct.pack("<HH", 3900, 3900))),
            p.SENSOR: ({1, 5}, self._sensor),
            p.READ_HP: ({4}, lambda b: self._read(b, (b"HP",))),
            p.WRITE_HP: (range(4, 241), lambda b: self._write(b, (b"HP",))),
            p.READ_SP: ({4}, lambda b: self._read(b, (b"SP", b"ST"))),
            p.WRITE_SP: (range(4, 241), lambda b: self._write(b, (b"SP", b"ST"))),
            p.READ_LOG: ({7}, self._ok), p.ERASE_LOG: ({0}, self._ok),      # the log is always empty
            p.GET_RTC: ({0}, self._get_clock), p.SET_RTC: ({6}, self._set_clock),
            p.READ_BLE: ({0}, lambda b: (p.OK, self.raw["BP01"] + self.raw["BP02"])),
            p.WRITE_BLE: ({7}, self._write_ble),
        }

    # ---- commands ------------------------------------------------------------
    def handle(self, frame):
        """One request frame in, one response frame out."""
        req = p.parse_request(frame)
        if req is None:
            return p.response(frame[0] if frame else 0, p.CRC_ERR)
        op, payload = req
        if not self.authed:
            return p.response(op, *(self._auth(payload) if op == p.AUTH else (p.USER_CLASS_ERR,)))
        if op not in self.commands:
            return p.response(op, p.OPCODE_ERR)
        lengths, handler = self.commands[op]
        return p.response(op, *(handler(payload) if len(payload) in lengths else (p.LEN_ERR,)))

    def _auth(self, payload):
        # Checks the length only. The signature is NOT verified, so no keys are needed.
        if len(payload) != AUTH_LEN:
            return (p.LEN_ERR,)
        self.authed = self.accept_login
        return (p.OK, bytes([ADMIN])) if self.authed else (p.INVALID, b"\x00")

    def _ok(self, payload):
        return (p.OK,)

    def _end_session(self, payload):
        self.authed = self.sensing = False
        self.stim_since = None
        return (p.OK,)

    def _start(self, payload):
        if self.fail_stim:
            return (p.INVALID,)
        self.stim_since = self.now
        return (p.OK,)

    def _stop(self, payload):
        self.stim_since = None
        return (p.OK,)

    def _measure(self, value):
        return (p.INVALID,) if self.sensing else (p.OK, value)

    def _sensor(self, payload):
        sensor = payload[0]
        fs = 256.0 if sensor in (1, 2) else 5000.0
        if len(payload) == 5:
            asked = struct.unpack("<f", payload[1:])[0]
            if asked < 1.5 or asked > 6553.5:
                return (p.INVALID,)
            fs = float(int(asked)) if asked == asked else fs
        self.serial = 0
        if sensor > 4:
            return (p.INVALID,)
        self.sensing = sensor != 0
        if not self.sensing:
            return (p.OK,)
        self.fs = fs
        return p.OK, bytes([0]) + self.buffer       # packet 0 is leftover samples, not new data

    def _read(self, payload, prefixes):
        key = payload.decode("latin-1")
        if payload[:2] not in prefixes or (key not in self.raw and key not in self.values):
            return (p.INVALID,)
        if key in self.raw:
            return p.OK, payload + self.raw[key]
        # The firmware rounds down here, so a few settings read back one step low (4.3 mA reads as 4.2).
        return p.OK, payload + struct.pack("<H", int(self.values[key] / VALUES[key][3]))

    def _write(self, payload, prefixes):
        key, data = payload[:4].decode("latin-1"), payload[4:]
        if payload[:2] not in prefixes:
            return (p.INVALID,)
        if not data:                                # no value means "reset to default"
            if key in self.raw:
                self.raw[key] = RAW[key]
            elif key in self.values:
                self.values[key] = VALUES[key][2]
            return (p.OK,)
        if key in self.raw:
            if len(data) != len(self.raw[key]):
                return (p.LEN_ERR,)
            self.raw[key] = data
            return (p.OK,)
        if key not in self.values:
            return (p.INVALID,)
        if len(data) != 2:
            return (p.LEN_ERR,)
        low, high, _, step = VALUES[key]
        value = struct.unpack("<H", data)[0] * step
        if not low <= value <= high:
            return (p.INVALID,)
        self.values[key] = value
        return (p.OK,)

    def _write_ble(self, payload):
        self.raw["BP01"], self.raw["BP02"] = payload[:6], payload[6:]
        return (p.OK,)

    def _set_clock(self, payload):
        y, mo, d, h, mi, s = payload
        if not (y <= 99 and 1 <= mo <= 12 and 1 <= d <= 31 and h <= 23 and mi <= 59 and s <= 59):
            return (p.INVALID,)
        self.clock, self.clock_set = payload, self.now
        return (p.OK,)

    def _get_clock(self, payload):
        y, *rest = self.clock
        try:
            n = dt.datetime(2000 + y, *rest) + dt.timedelta(seconds=self.now - self.clock_set)
        except ValueError:                          # the firmware accepts dates like 31 February
            return p.OK, self.clock
        return p.OK, bytes([n.year % 100, n.month, n.day, n.hour, n.minute, n.second])

    # ---- sensor stream -------------------------------------------------------
    def next_packet(self):
        """Advance one packet of simulated time and return its sensor frame (None if idle)."""
        t = self.now + np.arange(SAMPLES) / self.fs
        self.now += SAMPLES / self.fs
        if not self.sensing:
            return None
        stim = []
        if self.stim_since is not None:
            period = 1 / self.stim_hz
            first = max(0, int((t[0] - self.stim_since - 0.01) / period))
            last = int((t[-1] - self.stim_since) / period)
            stim = [self.stim_since + k * period for k in range(first, last + 1)]
        self.serial = (self.serial + 1) % 100
        self.buffer = self.signal(t, stim, self.rng).tobytes()
        return p.response(p.SENSOR, p.OK, bytes([self.serial]) + self.buffer)
