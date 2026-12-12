"""A simulated Gen2 IPG. Rules follow app_mode_ble_active.c and app_mode_ble_connection.c.

Simulation only: it never talks to a stimulator and is not a safety model of the device.
"""
import datetime as dt
import struct

import numpy as np

from . import protocol as p

SAMPLES = 100
ADMIN = 0xFF
AUTH_LEN = 96 + 6 + 4          # ECDSA data + firmware version + BLE ID


def synthetic_emg(t, stim_times, rng, line=350.0, noise=25.0, response=700.0):
    """Offset + 60 Hz mains + noise + a biphasic evoked response 2 ms after each pulse."""
    x = 1700 + line * np.sin(2 * np.pi * 60 * t) + rng.normal(0, noise, t.size)
    for s in stim_times:
        u = (t - s - 0.002) / 0.0008
        x += response * -u * np.exp(0.5 - u ** 2 / 2)
    return np.clip(np.rint(x), 0, 2552).astype("<u2")


class VirtualIPG:
    def __init__(self, seed=0, stim_hz=2.0, signal=synthetic_emg):
        self.rng = np.random.default_rng(seed)
        self.stim_hz, self.signal = stim_hz, signal
        self.authed = self.sensing = False
        self.stim_since = None
        self.fail_stim = False              # set True to make the next start be refused
        self.now = 0.0                      # simulated seconds
        self.fs, self.serial = 6400.0, 0

    # ---- commands ------------------------------------------------------------
    def handle(self, frame):
        """One request frame in, one response frame out."""
        req = p.parse_request(frame)
        if req is None:
            return p.response(frame[0] if frame else 0, p.CRC_ERR)
        op, payload = req
        if op == p.AUTH and not self.authed:
            return self._auth(payload)
        if not self.authed:
            return p.response(op, p.USER_CLASS_ERR)
        handler = {p.START_STIM: self._start, p.STOP_STIM: self._stop, p.SENSOR: self._sensor,
                   p.IMPEDANCE: self._impedance, p.BATTERY: self._battery,
                   p.GET_RTC: self._rtc}.get(op)
        if handler is None:
            return p.response(op, p.OPCODE_ERR)
        return p.response(op, *handler(payload))

    def _auth(self, payload):
        # Checks the length only. The signature is NOT verified, so no keys are needed.
        if len(payload) != AUTH_LEN:
            return p.response(p.AUTH, p.LEN_ERR)
        self.authed = True
        return p.response(p.AUTH, p.OK, bytes([ADMIN]))

    def _start(self, payload):
        if len(payload) > 1:
            return (p.LEN_ERR,)
        if self.fail_stim:
            self.fail_stim = False
            return (p.INVALID,)
        self.stim_since = self.now
        return (p.OK,)

    def _stop(self, payload):
        if payload:
            return (p.LEN_ERR,)
        self.stim_since = None
        return (p.OK,)

    def _sensor(self, payload):
        if len(payload) not in (1, 5):
            return (p.LEN_ERR,)
        sensor = payload[0]
        fs = 256.0 if sensor in (1, 2) else 5000.0
        if len(payload) == 5:
            fs = struct.unpack("<f", payload[1:])[0]
            if not 1.5 <= fs <= 6553.5:
                return (p.INVALID,)
        if sensor > 4:
            return (p.INVALID,)
        self.sensing, self.serial = sensor != 0, 0
        if self.sensing:
            self.fs = float(int(fs))
        return (p.OK,)

    def _impedance(self, payload):
        if payload:
            return (p.LEN_ERR,)
        return (p.INVALID,) if self.sensing else (p.OK, struct.pack("<H", 1000))

    def _battery(self, payload):
        if payload:
            return (p.LEN_ERR,)
        return (p.INVALID,) if self.sensing else (p.OK, struct.pack("<HH", 3900, 3900))

    def _rtc(self, payload):
        if payload:
            return (p.LEN_ERR,)
        n = dt.datetime.now()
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
        self.serial = (self.serial + 1) % 100        # the first packet sent is number 1
        x = self.signal(t, stim, self.rng)
        return p.response(p.SENSOR, p.OK, bytes([self.serial]) + x.tobytes())
