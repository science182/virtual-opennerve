Scripts behind numbers in FIRMWARE_FINDINGS.md that the tests don't check. Run each from `virtual-opennerve/`.
Fixed random seeds, so re-runs give the same counts. `nerve_block_random_500.py` with `OPENNERVE_FW` set to a fixed copy (`fixes.make_copy(path, [*FIXES, *BLOCK_FIXES])`) gives the fixed-copy numbers.
