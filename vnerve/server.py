"""Puts the virtual IPG on a serial port, so other programs can talk to it as if it were plugged in."""
import select
import time

import numpy as np

from . import protocol as p


class PseudoPort:
    """A made-up serial port (Mac and Linux). Programs open `name`."""

    def __init__(self):
        import os
        import pty
        import tty
        self._os = os
        self._fd, self._other_end = pty.openpty()
        tty.setraw(self._other_end)
        self.name = os.ttyname(self._other_end)

    def read(self, timeout):
        return self._os.read(self._fd, 4096) if select.select([self._fd], [], [], timeout)[0] else b""

    def write(self, data):
        self._os.write(self._fd, data)


class SerialPort:
    """A real port, or one half of a virtual COM pair on Windows. Needs pyserial."""

    def __init__(self, name, baud=115200):
        import serial
        self._port, self.name = serial.Serial(name, baud), name

    def read(self, timeout):
        self._port.timeout = timeout
        return self._port.read(max(1, self._port.in_waiting))

    def write(self, data):
        self._port.write(data)


def serve(device, port, loss=0.0, seed=0, stop=lambda: False):
    """Answer commands and stream sensor packets in real time until stop() is true."""
    rng, buf, last_rx, due = np.random.default_rng(seed), b"", 0.0, None
    while not stop():
        wait = 0.02 if due is None else min(0.02, max(0.0, due - time.monotonic()))
        data = port.read(wait)
        if data:
            buf, last_rx = buf + data, time.monotonic()
        while buf:
            size = p.REQ_HEADER + buf[1] + p.CRC if len(buf) > 1 else None
            if (size is None or len(buf) < size) and time.monotonic() - last_rx < 0.1:
                break                                   # the rest may still be on its way
            frame, buf = buf[:size], buf[size:] if size else b""
            if p.parse_request(frame) is None:
                buf = b""                               # like the firmware: one error, then start clean
            was_sensing = device.sensing
            port.write(device.handle(frame))
            if device.sensing and (not was_sensing or frame[0] == p.SENSOR):
                due = time.monotonic() + 100 / device.fs
            elif not device.sensing:
                due = None
        while due is not None and time.monotonic() >= due:
            packet = device.next_packet()
            if rng.random() >= loss:
                port.write(packet)
            due += 100 / device.fs
