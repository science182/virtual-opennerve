"""Sends the same commands to the simulator and to the IPG's own C code, and expects identical bytes back.

Needs a C compiler and a copy of OpenNerve-Implantable-Pulse-Generator (set OPENNERVE_FW to its folder).
"""
import pathlib
import random
import re
import struct
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "firmware_check"))
import firmware                                                                     # noqa: E402
from vnerve import protocol as p                                                    # noqa: E402
from vnerve.device import AUTH_LEN, VirtualIPG                                      # noqa: E402
from vnerve.parameters import RAW, VALUES                                           # noqa: E402

pytestmark = pytest.mark.skipif(not firmware.FW.exists(), reason="firmware source not found")

KEYS = {"HP09", "HP12"}                                  # public keys: blank in the simulator
NOT_SIMULATED = {0x47, 0x48, 0x49, 0xF3, 0xF6}           # accelerometer, firmware update, start state
ENDS_SESSION = {p.SHUTDOWN, p.REBOOT}
IDS = [k.encode() for k in (*VALUES, *RAW) if k not in KEYS] + [b"HP20", b"SP99", b"XX01", b"TP01"]


def pair(login=True):
    real, sim = firmware.Firmware(), VirtualIPG()
    sim.raw["HP05"] = None
    if login:
        assert real.handle(p.request(p.AUTH, bytes(AUTH_LEN))) == sim.handle(p.request(p.AUTH, bytes(AUTH_LEN)))
        sim.raw["HP05"] = real.handle(p.request(p.READ_HP, b"HP05"))[7:13]          # build date
        clock = p.request(p.SET_RTC, bytes([26, 1, 2, 3, 4, 5]))
        assert real.handle(clock) == sim.handle(clock)
    return real, sim


def random_frame(r):
    op = r.choice([o for o in range(256) if o not in NOT_SIMULATED | ENDS_SESSION]) if r.random() < .2 else \
        r.choice([o for o in (*range(0xA2, 0xB2), 0xF0, 0xF1, 0xF2)])
    if r.random() < .2:
        body = r.randbytes(r.randrange(0, 12))
    elif op in (p.READ_HP, p.READ_SP, p.WRITE_HP, p.WRITE_SP):
        key = r.choice(IDS)
        body = key
        if op in (p.WRITE_HP, p.WRITE_SP) and r.random() < .85 and key != b"HP05":
            name = key.decode()
            body += r.randbytes(len(RAW[name])) if name in RAW else struct.pack("<H", r.choice(
                [r.randrange(0, 60), r.randrange(0, 1500), r.randrange(65536)]))
    elif op == p.SENSOR:
        body = bytes([r.randrange(6)]) + (struct.pack("<f", r.choice([1.4, 1.5, 256, 6400, 6553.5, 6554])) if r.random() < .5 else b"")
    elif op == p.SET_RTC:
        body = bytes([r.randrange(102), r.randrange(14), r.randrange(33), r.randrange(25), r.randrange(61), r.randrange(61)])
    else:
        body = bytes({p.READ_LOG: 7, p.WRITE_BLE: 7}.get(op, 0))
    if op == p.WRITE_HP and body == b"HP05":
        body = b"HP01"
    frame = bytearray(p.request(op, body))
    if r.random() < .05:
        frame[r.choice([-1, -2])] ^= 1 << r.randrange(8)
    return bytes(frame)


@pytest.mark.parametrize("seed", range(20))
def test_same_answers_to_random_commands(seed):
    r, (real, sim) = random.Random(seed), pair()
    for i in range(1000):
        sim.fail_stim = r.random() < .3
        real.set(therapy_ok=not sim.fail_stim)
        frame = random_frame(r)
        assert sim.handle(frame) == real.handle(frame), f"step {i}: {frame.hex(' ')}"


def test_same_answers_before_login():
    real, sim = pair(login=False)
    for op in set(range(256)) - {p.AUTH}:
        assert sim.handle(p.request(op)) == real.handle(p.request(op)), hex(op)
    for n in (0, 105, 107):
        assert sim.handle(p.request(p.AUTH, bytes(n))) == real.handle(p.request(p.AUTH, bytes(n)))
    sim.accept_login = False
    real.set(admin_ok=False)
    assert sim.handle(p.request(p.AUTH, bytes(AUTH_LEN))) == real.handle(p.request(p.AUTH, bytes(AUTH_LEN)))


@pytest.mark.parametrize("op", sorted(ENDS_SESSION))
def test_same_answer_to_session_end(op):
    real, sim = pair()
    assert sim.handle(p.request(op)) == real.handle(p.request(op))


def test_every_setting_at_every_step():
    real, sim = pair()
    for key, (low, high, _, step) in VALUES.items():
        read, write = (p.READ_HP, p.WRITE_HP) if key[:2] == "HP" else (p.READ_SP, p.WRITE_SP)
        for n in range(round(low / step) - 1, round(high / step) + 2):
            if n >= 0:
                for frame in (p.request(write, key.encode() + struct.pack("<H", n)), p.request(read, key.encode())):
                    assert sim.handle(frame) == real.handle(frame), (key, n)


def test_settings_table_matches_source():
    text = (firmware.FW / "App/Functions/Src/app_func_parameter.c").read_text()
    header = (firmware.FW / "App/Functions/Inc/app_func_parameter.h").read_text()
    ids = dict(re.findall(r'#define\s+(\w+)\s+"(\w{4})"', header))
    listed = {ids[n] for n in re.findall(r"^\s*\{(\w+),\s*0U,", text, re.M)}
    assert listed - {"TP01", "BP03"} == set(VALUES) | set(RAW)


def test_streams_number_packets_the_same_way():
    real, sim = pair()
    start = p.request(p.SENSOR, b"\x03" + struct.pack("<f", 6400))
    for _ in range(2):                                   # twice: the second start reply holds old samples
        sim.handle(start), real.handle(start)
        numbers = [x[2][0] for x in p.ResponseReader().feed(real.stream(205))]
        assert numbers == [p.ResponseReader().feed(sim.next_packet())[0][2][0] for _ in range(205)]
    for dev, last in ((sim, sim.buffer), (real, b"\x09" * 200)):
        assert p.ResponseReader().feed(dev.handle(start))[0][2] == b"\x00" + last
