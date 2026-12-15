"""The original firmware breaks exactly the rules we reported; the copy with every fix breaks none."""
import json
import os
import pathlib
import subprocess
import sys

import pytest

CHECK = pathlib.Path(__file__).parent.parent / "firmware_check"
sys.path.insert(0, str(CHECK))
import firmware                                                                     # noqa: E402
import fixes                                                                        # noqa: E402

pytestmark = pytest.mark.skipif(not firmware.FW.exists(), reason="firmware source not found")


def broken(root):
    r = subprocess.run([sys.executable, CHECK / "rules.py"], capture_output=True, text=True, env={**os.environ, "OPENNERVE_FW": str(root)})
    return {k for line in r.stdout.splitlines() for k, v in json.loads(line).items() if v}


def test_original():
    assert broken(firmware.REPO) == {"polarity", "ramp", "impedance", "switching", "handover", "safe_limit", "settings", "recording", "memory"}


def test_fixed(tmp_path):
    assert broken(fixes.make_copy(tmp_path)) == set()


@pytest.mark.parametrize("n, rule", [(1, "settings"), (2, "recording"), (3, "memory"), (4, "polarity handover"), (5, "impedance switching handover"), (6, "ramp"), (7, "memory"), (8, "safe_limit")])
def test_each_fix_is_needed(tmp_path, n, rule):
    assert broken(fixes.make_copy(tmp_path, [k for k in fixes.FIXES if k != n])) == set(rule.split())
