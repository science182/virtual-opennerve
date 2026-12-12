import struct

import numpy as np
import pytest

from vnerve import protocol as p
from vnerve.device import AUTH_LEN, VirtualIPG
from vnerve.recording import check, record


def ask(dev, op, payload=b""):
    return p.ResponseReader().feed(dev.handle(p.request(op, payload)))[0]


@pytest.fixture
def dev():
    d = VirtualIPG()
    assert ask(d, p.AUTH, bytes(AUTH_LEN)) == (p.AUTH, p.OK, b"\xff")
    return d


def test_crc_is_ccitt_false():
    assert p.crc_hqx(b"123456789", 0xFFFF) == 0x29B1      # published check value


def test_everything_but_auth_is_refused_before_login():
    assert ask(VirtualIPG(), p.GET_RTC)[1] == p.USER_CLASS_ERR


def test_bad_crc(dev):
    bad = bytearray(p.request(p.START_STIM)); bad[-1] ^= 1
    assert p.ResponseReader().feed(dev.handle(bytes(bad)))[0][1] == p.CRC_ERR
    assert dev.stim_since is None


def test_battery_and_impedance_refused_while_sensing(dev):
    assert ask(dev, p.BATTERY)[1] == p.OK
    ask(dev, p.SENSOR, b"\x03")
    assert ask(dev, p.BATTERY)[1] == ask(dev, p.IMPEDANCE)[1] == p.INVALID


def test_sample_rate_limits(dev):
    assert ask(dev, p.SENSOR, b"\x03" + struct.pack("<f", 7000))[1] == p.INVALID


def test_packet_numbers_start_at_1_and_wrap(dev):
    ask(dev, p.SENSOR, b"\x03" + struct.pack("<f", 6400))
    nums = [p.ResponseReader().feed(dev.next_packet())[0][2][0] for _ in range(101)]
    assert nums == [*range(1, 100), 0, 1]


def test_reader_resyncs_after_garbage():
    r = p.ResponseReader()
    good = p.response(p.BATTERY, p.OK, b"\x01\x02\x03\x04")
    assert r.feed(b"\x00\x01" + good + good[:3]) == [(p.BATTERY, p.OK, b"\x01\x02\x03\x04")]
    assert len(r.feed(good[3:])) == 1


@pytest.mark.parametrize("loss", [0.0, 0.02, 0.1, 0.3])
def test_packet_numbers_recover_exact_loss(tmp_path, loss):
    f = tmp_path / "r.csv"
    lost = record(VirtualIPG(), f, 60, loss=loss, jitter_ms=12, seed=3)
    tail = 0
    while 3840 - 1 - tail in lost:                          # losses after the last packet leave no trace
        tail += 1
    assert check(f)["lost"] == len(lost) - tail


def test_refused_stim_is_not_logged(tmp_path, dev):
    dev.fail_stim = True
    record(dev, tmp_path / "r.csv", 3, stim=(1, 2))
    assert "STIM_ON" not in (tmp_path / "r.csv").read_text()


def test_second_recording_starts_with_leftover_samples(tmp_path, dev):
    record(dev, tmp_path / "a.csv", 1)
    record(dev, tmp_path / "b.csv", 1)
    a, b = ([l for l in (tmp_path / f).read_text().splitlines() if l[:1].isdigit()] for f in ("a.csv", "b.csv"))
    assert b[0].endswith(",packet,0")
    assert b[1].split(",")[1:] == a[-2].split(",")[1:]
    assert check(tmp_path / "b.csv") | {"timestamp_estimate_pct": 0} == {
        "received": 64, "lost": 0, "loss_pct": 0, "timestamp_estimate_pct": 0, "starts_with_stale_packet": True}


def test_stim_response_is_in_the_data(tmp_path):
    quiet, active = VirtualIPG(), VirtualIPG()
    amp = []
    for d, stim in ((quiet, None), (active, (0, 10))):
        record(d, tmp_path / "r.csv", 5, stim=stim)
        rows = [l.split(",") for l in (tmp_path / "r.csv").read_text().split("-" * 52 + "\n")[1].splitlines()]
        x = np.concatenate([np.array(r[1:], float) for r in rows if r[1] not in ("packet", "event")][2::2])
        amp.append(np.ptp(x))
    assert amp[1] > amp[0] + 300
