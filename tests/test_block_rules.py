"""Nerve-block mode: what the original breaks, what each fix cures, and proof that every rule can fail."""
import json
import os
import pathlib
import subprocess
import sys

import pytest

CHECK = pathlib.Path(__file__).parent.parent / "firmware_check"
sys.path.insert(0, str(CHECK))
import fixes                                                                        # noqa: E402
from firmware import FW                                                              # noqa: E402

pytestmark = pytest.mark.skipif(not FW.exists(), reason="firmware source not found")

ALL = [*fixes.FIXES, *fixes.BLOCK_FIXES]


def broken(root=None):
    env = {**os.environ, **({"OPENNERVE_FW": str(root)} if root else {})}
    r = subprocess.run([sys.executable, str(CHECK / "block_rules.py")], capture_output=True, text=True, env=env, check=True)
    lines = [json.loads(x) for x in r.stdout.splitlines()]
    assert len(lines) == 7
    return {k for x in lines for k, v in x.items() if v}


def test_original_firmware():
    assert broken() == {"limits", "updates", "balance"}


def test_fixed_copy(tmp_path):
    assert broken(fixes.make_copy(tmp_path, ALL)) == set()


@pytest.mark.parametrize("without, problems", [(10, {"balance"}), (11, {"limits", "updates"})])
def test_each_fix_cures_only_its_own_problem(tmp_path, without, problems):
    assert broken(fixes.make_copy(tmp_path, [n for n in ALL if n != without])) == problems


@pytest.mark.parametrize("old, new, rule", [
    ("sineWave.update_interval_us * i;", "sineWave.update_interval_us * i / 2;", "shape"),
    ("sineWave.sel_negative.ch3 = !sineWave", "sineWave.sel_negative.ch3 = sineWave", "shape"),
    ("TIM_CH_SINE_POLR, sineWave.period_us / 2)", "TIM_CH_SINE_POLR, sineWave.period_us / 3)", "switching"),
    ("if (curr_timer < sineWave.train_on_duration_us) {", "if (curr_timer < sineWave.train_period_us) {", "trains"),
    ("pulseWave1.sel_negative.ch1 = !pulseWave1", "pulseWave1.sel_negative.ch1 = pulseWave1", "both"),
])
def test_rules_notice_planted_mistakes(tmp_path, old, new, rule):
    root = fixes.make_copy(tmp_path, ALL)
    path = root / "Gen2 PCBA/FW-MCU-H2/FW-NIH-MCU-H2" / fixes.STIM
    text = path.read_text()
    assert text.count(old) == 1
    path.write_text(text.replace(old, new))
    assert rule in broken(root)
