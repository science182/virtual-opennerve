Scripts behind numbers in FIRMWARE_FINDINGS.md that the tests don't check. Run each from `virtual-opennerve/`.
Fixed random seeds, so re-runs give the same counts. `nerve_block_random_500.py` with `OPENNERVE_FW` set to a fixed copy (`fixes.make_copy(path, [*FIXES, *BLOCK_FIXES])`) gives the fixed-copy numbers.

## `wide_fingerprint.py` (2026-12-19)
The scoring fingerprint samples 1-100 Hz and trains up to 20 s. This re-checks, at 100-2,000 Hz and trains of 20-300 s, every planted change judged "no effect" and every caught change the scoring fingerprint couldn't see. Result (`results/wide_fingerprint.txt`, `.csv`): all 8 silent catches change output (no false alarms among 569 catches); 4 of 495 "no effect" changes do change output and now count as missed: 311/370 (84%), 258/377 (68%). Takes about 14 minutes.

## `pulsepal_wide.py` (2026-12-21)
The same question for Pulse Pal, where the first fingerprint sent only six kinds of command. Sends every command except op 86 to each of the 117 planted copies. Result (`results/pulsepal_wide.txt`, `.csv`): 94 change behaviour, not 48, so the rules' score is 45/94 (48%), not 45/48 (94%). Takes about 7 minutes. `results/pulsepal_planted.txt` keeps the original, superseded count.

The same check also decides what counts as a change in `other_devices/pulsepal/plant_fresh.py`: 200 new mistakes, 148 that change behaviour, 135 caught by rules 1-37 (`results/pulsepal_fresh.txt`, `.csv`). About 40 minutes.

## `stronger_tools.py` (2026-12-21)
Is the tools' low score just their settings? Runs clang with `-Weverything` and the analyzer's general checks, experimental ones included, on all 1,994 saved mistakes that compiled. The plan was committed before the first run on planted mistakes. Two commits followed it only to get the script to start: an option some C++ checks need, and the right clean copy for each set.

| Set | Change behaviour | Rules | Tools, usual settings | Tools, strict | Rules or strict tools |
|---|---|---|---|---|---|
| OpenNerve tune | 357 | 308 (86%) | 26 (7%) | 80 (22%) | 325 (91%) |
| **OpenNerve final** | 370 | 311 (84%) | 16 (4%) | **70 (19%)** | 324 (88%) |
| OpenNerve new types | 377 | 258 (68%) | 35 (9%) | 65 (17%) | 265 (70%) |
| Pulse Pal first, rules 1-18 | 94 | 45 (48%) | 11 (12%) | 20 (21%) | 55 (59%) |
| Pulse Pal fresh, rules 1-37 | 148 | 135 (91%) | 4 (3%) | 17 (11%) | 136 (92%) |

- The comparison favours the tools: they are told what the clean code says, and any difference counts, even a message that only disappears (9 of the 70).
- Without that reference, the strict settings already give 156 messages on the clean OpenNerve files and 439 on Pulse Pal.
- 41 of the 70 come from one experimental check, for on/off choices whose two sides have become the same.
- They also flagged 10 of the 90 final-set mistakes that change nothing we can see. That isn't necessarily wrong: odd code can be harmless.
- Not tested: cppcheck, commercial or MISRA checkers.

About 11 minutes. Results in `results/stronger_tools.txt`, `.csv`.

## `missed_reach.py`, `missed_size.py`, `train_balance.py` (2026-12-21)
Many missed mistakes looked harmless, but nobody had checked. `missed_reach.py` (plan committed before its first run) sorts all 178 misses on the two scored OpenNerve sets by the most important thing that changed:

| | Final | New types | Total |
|---|---|---|---|
| Reaches the output, a reading, a saved setting or whether therapy starts | 26 | 13 | 39 |
| Only a warning count, settling or watchdog time, or the log | 16 | 36 | 52 |
| Only the order, number or length of internal steps | 17 | 70 | 87 |

- For repeated and swapped lines, 1 of 95 misses reaches the output, and that one does nothing with two different electrodes. That explains the 21-22% scores on those types.
- `missed_size.py` (exploratory, written after that result) measures the 39 at 300 settings with two different electrodes: 12 do nothing there, 8 are small (2 mV or 3% at most), 19 are sizeable.
- Every one still counts as missed. "Order only" doesn't prove harmless: states lasting microseconds and real parts are not modelled.
- `train_balance.py` measures prediction 12.

Results in `results/missed_*.csv`, `.txt` and `results/train_balance.*`.
