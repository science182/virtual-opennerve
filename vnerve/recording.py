"""Record from a device into ONrecorder's CSV format 2, and check recordings for lost packets."""
import struct

import numpy as np

from . import protocol as p
from .device import AUTH_LEN


def record(device, path, seconds, stim=None, fs=6400.0, sensor=3, loss=0.0, jitter_ms=0.0, seed=0):
    """Record `seconds` of data. stim=(on_s, off_s). Returns the true list of lost packet indices."""
    rng, reader, lost = np.random.default_rng(seed), p.ResponseReader(), []
    send = lambda op, payload=b"": reader.feed(device.handle(p.request(op, payload)))[0]
    if not device.authed and send(p.AUTH, bytes(AUTH_LEN))[1] != p.OK:
        raise RuntimeError("authentication refused")
    _, status, reply = send(p.SENSOR, bytes([sensor]) + struct.pack("<f", fs))
    if status != p.OK:
        raise RuntimeError("sensor refused")
    start, edges, last_ms = device.now, [], int(device.now * 1000)
    if stim:
        edges = [(stim[0], p.START_STIM, "STIM_ON"), (stim[1], p.STOP_STIM, "STIM_OFF")]

    def save(payload):
        x = np.frombuffer(payload, "<u2", offset=1)
        f.write(f"{last_ms},packet,{payload[0]}\n")
        f.write(f"{last_ms},{','.join(map(str, x))}\n")
        f.write(f"{last_ms},{','.join(f'{v:.6f}' for v in x - x.mean())}\n")

    with open(path, "w") as f:
        f.write(f"Signal Type,EMG{sensor - 2}\nCSV Format Version,2\nSample Rate (raw),{fs:g}\n"
                f"Saved Sample Rate (Hz),{fs:g}\nSource,Virtual OpenNerve (simulated data)\n{'-' * 52}\n")
        save(reply)                             # ONrecorder saves the start reply (packet 0) too
        for i in range(int(round(seconds * fs / 100))):
            while edges and device.now - start >= edges[0][0]:
                _, op, name = edges.pop(0)
                if send(op)[1] == p.OK:
                    f.write(f"{int(device.now * 1000)},event,{name}\n")
            frame = device.next_packet()
            if rng.random() < loss:
                lost.append(i)
                continue
            _, _, payload = reader.feed(frame)[0]
            last_ms = max(last_ms, int(device.now * 1000 + rng.exponential(jitter_ms or 1e-9)))
            save(payload)
    send(p.SENSOR, b"\x00")
    return lost


def check(path):
    """Loss measured from packet numbers, next to the older estimate from timestamps alone.

    A first row numbered 0 is the reply to "start sensor": leftover samples, so it is not counted as data.
    Packets lost after the last saved one leave no trace, and 100 or more lost in a row cannot be told apart.
    """
    ts, num, fs = [], [], None
    with open(path) as f:
        for line in f:
            if line.startswith("---"):
                break
            key, _, value = line.strip().partition(",")
            if key == "Saved Sample Rate (Hz)":
                fs = float(value)
        for line in f:
            a = line.split(",", 3)
            if a[1] == "packet":
                ts.append(int(a[0])); num.append(int(a[2]))
    ts, num = np.array(ts), np.array(num)
    lost = int(((np.diff(num) - 1) % 100).sum())
    stale = int(num[0] == 0)
    received, ts = len(num) - stale, ts[stale:]
    span = (ts[-1] - ts[0]) / 1000 * fs / 100 + 1
    return {"received": received, "lost": lost, "loss_pct": 100 * lost / (lost + received),
            "timestamp_estimate_pct": 100 * (1 - received / span), "starts_with_stale_packet": bool(stale)}
