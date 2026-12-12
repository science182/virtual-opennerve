import os
import select
import struct
import subprocess
import sys
import time

import pytest

from vnerve import protocol as p
from vnerve.device import AUTH_LEN

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="uses a Unix pseudo-port")


class Client:
    def __init__(self, path):
        self.fd, self.reader = os.open(path, os.O_RDWR | os.O_NOCTTY), p.ResponseReader()

    def listen(self, seconds, count=None):
        got, end = [], time.monotonic() + seconds
        while time.monotonic() < end and (count is None or len(got) < count):
            if select.select([self.fd], [], [], 0.05)[0]:
                got += self.reader.feed(os.read(self.fd, 4096))
        return got

    def ask(self, op, payload=b""):
        os.write(self.fd, p.request(op, payload))
        return self.listen(2, 1)[0]


@pytest.fixture
def client():
    proc = subprocess.Popen([sys.executable, "-m", "vnerve", "serve"], stdout=subprocess.PIPE, text=True)
    c = Client(proc.stdout.readline().split(" on ")[1].split(";")[0])
    yield c
    os.close(c.fd)
    proc.terminate()
    proc.wait()


def test_onrecorder_connection_sequence(client):
    """The commands ONrecorder sends when it connects over USB, in order (Form1.cs)."""
    assert client.ask(p.GET_RTC)[1] == p.USER_CLASS_ERR                  # port probe before login
    assert client.ask(p.AUTH, bytes(AUTH_LEN))[2] == b"\xff"
    assert client.ask(p.WRITE_BLE, b"000000\x00")[1] == p.OK
    assert client.ask(p.READ_HP, b"HP05")[2][:4] == b"HP05"
    assert client.ask(p.READ_BLE)[2] == b"000000\x00"
    assert client.ask(p.SET_RTC, bytes([26, 1, 2, 3, 4, 5]))[1] == p.OK


def test_streams_at_the_right_speed(client):
    client.ask(p.AUTH, bytes(AUTH_LEN))
    assert len(client.ask(p.SENSOR, b"\x03" + struct.pack("<f", 6400))[2]) == 201
    got = client.listen(2)
    assert 115 <= len(got) <= 135                                        # 64 packets a second
    assert [x[2][0] for x in got] == [(i + 1) % 100 for i in range(len(got))]


def test_recovers_from_a_cut_off_command(client):
    os.write(client.fd, b"\xa8\x05\x01")
    assert client.listen(2, 1) == [(p.BATTERY, p.CRC_ERR, b"")]
    assert client.ask(p.AUTH, bytes(AUTH_LEN))[1] == p.OK
