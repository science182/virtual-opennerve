"""Each Stimulator and Firmware must start clean, however many others are open."""
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "firmware_check"))
import firmware                                                                     # noqa: E402
from vnerve import protocol as p                                                    # noqa: E402

pytestmark = pytest.mark.skipif(not firmware.FW.exists(), reason="firmware source not found")


def test_stimulators_do_not_share_state():
    def use(s):
        out = s.history(), s.facts(), s.still_on()
        s.run(20)
        s.impedance(1000)
        return out
    keep, s, first = [], None, None
    for i in range(12):
        s = firmware.Stimulator(SP10=1 + i % 5, SP09=1 + (i + 2) % 5)         # opened while the last one is still open
        first = first or use(firmware.Stimulator(SP10=1, SP09=3))
        before = s.history()
        if i % 4 == 0:
            keep.append(s)
        use(firmware.Stimulator(SP10=2, SP09=1))
        assert s.history() == before                                           # another one running changes nothing
        assert use(s) == first


def test_firmware_starts_logged_out():
    f = None
    for _ in range(5):
        f = firmware.Firmware()
        assert f.handle(p.request(p.READ_SP, b"SP02"))[2] == 0xF3
        assert f.handle(p.request(p.AUTH, bytes(106)))[2] == 0
