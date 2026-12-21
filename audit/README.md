Scripts behind numbers in FIRMWARE_FINDINGS.md that the tests don't check. Run each from `virtual-opennerve/`.
Fixed random seeds, so re-runs give the same counts. `nerve_block_random_500.py` with `OPENNERVE_FW` set to a fixed copy (`fixes.make_copy(path, [*FIXES, *BLOCK_FIXES])`) gives the fixed-copy numbers.

## `wide_fingerprint.py` (2026-12-19)
The scoring fingerprint samples 1-100 Hz and trains up to 20 s. This re-checks, at 100-2,000 Hz and trains of 20-300 s, every planted change judged "no effect" and every caught change the scoring fingerprint couldn't see. Result (`results/wide_fingerprint.txt`, `.csv`): all 8 silent catches change output (no false alarms among 569 catches); 4 of 495 "no effect" changes do change output and now count as missed: 311/370 (84%), 258/377 (68%). Takes about 14 minutes.

## `pulsepal_wide.py` (2026-12-21)
The same question for Pulse Pal, where the first fingerprint sent only six kinds of command. Sends every command except op 86 to each of the 117 planted copies. Result (`results/pulsepal_wide.txt`, `.csv`): 94 change behaviour, not 48, so the rules' score is 45/94 (48%), not 45/48 (94%). Takes about 7 minutes. `results/pulsepal_planted.txt` keeps the original, superseded count.

The same check also decides what counts as a change in `other_devices/pulsepal/plant_fresh.py`: 200 new mistakes, 148 that change behaviour, 135 caught by rules 1-37 (`results/pulsepal_fresh.txt`, `.csv`). About 40 minutes.
