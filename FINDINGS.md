# What the checks predict

**Every item here comes from simulation.** The firmware's own C code ran unmodified, but on simulated hardware. None of it has been confirmed on a real board, and none of it is a claim that anyone was harmed. Device teams have been told before anything was posted here. Corrections are welcome as issues.

## OpenNerve Gen2 IPG (CARSSCenter, firmware `3ee8bd0`)

| # | Prediction | Where | Rule / test |
|---|---|---|---|
| 1 | Settings 4.3, 8.1, 8.6 and 9.1 read back one step low (`uint16_t` cast rounds 42.999 down). The stored value is right. | `app_mode_ble_connection.c` | `tests/test_against_firmware.py` |
| 2 | The reply to "start sensor" is a full packet of leftover samples, numbered 0 | sensor start path | `tests/test_against_firmware.py` |
| 3 | Accelerometer replies point at a stack buffer after it goes out of scope (AddressSanitizer) | `OP_START_ACC` | rule `memory` |
| 4 | When anode and cathode are on different output buses (12 of 20 pairs, e.g. CH1/CH3), the reverse phase drives no current. Series capacitors are on every output. | `app_func_stim_stim1_start()` | rules `polarity`, `switching` |
| 5 | Impedance on those same 12 pairs isn't the load's impedance (the second test pulse has no path) | impedance test | rule `impedance` |
| 6 | If ramp-up + ramp-down is longer than train-on, the ramp-down is skipped (37 of 110 settings fall >20% in one step) | train timing | rule `ramp` |
| 7 | Every timestamped log entry writes one byte past a buffer (AddressSanitizer) | `app_func_logs.c:64` | rule `memory` |
| 8 | A reading of exactly 0 ohms stores NaN as the max safe amplitude, which disables the cap once the log is cleared. Probably rare. | `app_mode_impedance_test.c` | rule `safe_limit` |
| 9 | "High impedance" is never logged (the test current is derived from the limit it's compared with) | impedance test | `tests/test_stimulation_findings.py` |
| 10 | Nerve-block mode: sine trains that stop part-way restart at the same phase, so charge can be uneven (worst case fully one-sided) | nerve-block timing | block rule `balance` |
| 11 | Nerve-block mode: pulse and sine share one 2-byte I2C buffer; an update during the ~45 us transfer can give the pulse the sine's value (0.2 mA set, ~1.7 mA out in one case) | `bsp_sp_DAC80502_write_IT()` | block rule `updates` |
| 12 | With ramp-up and ramp-down both 0, trains at some rates (5 Hz included) deliver one unpaired reversed pulse: 49 forward, 50 reversed. Near zero with the default ramps. Series capacitors are on every output. | `app_func_stim_stim1_cb()` | gap rule `one_sided_ramp`, `audit/train_balance.py` |

Candidate fixes for each except 9 and 12 are in `firmware_check/fixes.py`. With all of them applied, the rules pass.

**Telling finding 4 apart on a bench:** a cross-bus pair should still show a *reversed* blip, from the series capacitors discharging through the load, but it should be small and fading (about 18% of the pulse with 4 x 22 uF in series per output, at 1 mA, 500 us, 1 k), not a flat full-height phase like CH1/CH2.

## MiniStiMo and RodentDBS (Rice University)

- **MiniStiMo** (`715363e`): settings are saved to flash bytes 5-6 but read back from 4-5, so current and ID are lost on restart. ckemere/MiniStiMo-Firmware#8
- **RodentDBS** (`91a35eb`): a settings change arriving in a ~120 us window can leave one direction on for ~43 ms (up to 65.5 ms). kemerelab/RodentDBS#8

Fixes and tests: `other_devices/device_fixes.py`, `tests/test_other_devices.py`.

## Stimjim (Open Ephys, `80aae6c`): blind test

14 rules were written from the README only and committed (`89cf33b`) before the firmware was opened. 12 hold. The two that don't are README/code mismatches, not crashes:
- `R1,2,1` (README: falling-edge trigger) makes IN1 a sync **output**.
- Mode 3 (README: grounded) leaves a channel set by hand (`M`/`V`) at its voltage during a train.

Planted mistakes: 5 of 6 caught. The miss has no effect on the output. See `tests/test_stimjim.py`, `results/stimjim_*.txt`.

## How good are the checks?

Planted single-line mistakes in the OpenNerve firmware, scored with the rules frozen first: 311 of 370 caught (84%) that compiled and changed behaviour, against 16 (4%) for `clang -Wall -Wextra` plus `clang --analyze`. On a second set of mistake types written afterwards: 258 of 377 (68%), tools 35 (9%). No false alarms: the fixed firmware breaks no rule in 10 of 10 runs. "Changed behaviour" was first judged on a sample of settings (up to 100 Hz, trains up to 20 s). A second, wider sample (100-2,000 Hz, trains of 20-300 s) re-checked every change judged "no effect": 4 of 495 did change the output, and are counted above as missed. It also showed that all 8 caught changes the first sample couldn't see are real changes, so none of the 569 catches is a false alarm. Scripts are in `audit/`.

**What the misses were (2026-12-21).** The rules missed 178 mistakes across the two sets (59 + 119). For 87 only the order, number or length of internal steps changed, and for 52 a warning count or log did. 39 reach the output: 12 of those do nothing with two different electrodes, 8 are small (2 mV or 3% at most), and 19 are sizeable. Most of the 19 fall in three gaps: the first pulse, one-sided ramps, and resistors other than 500 and 2000 ohm. Six rules now cover such gaps (`firmware_check/gap_rules.py`). They were written after seeing the misses, so no score uses them. One of them led to prediction 12: with both ramps set to 0, a train can deliver one unpaired pulse.

**Stricter tools (2026-12-21).** The tool scores above are for clang's usual settings. With nearly every clang warning and analyzer check on, experimental ones included, the tools catch 70 of 370 (19%) and 65 of 377 (17%). 13 and 7 of those are ones the rules missed, so using both catches 324 (88%) and 265 (70%). Details in `audit/README.md`.

## Pulse Pal 3 (Sanworks), blind test

18 rules written from Pulse Pal's documentation and committed before its firmware was read; firmware v22 then run unmodified on a simulated Teensy 4.1. All 18 hold. Trigger-to-output latency in simulation, 17.6-27.2 µs, matches Sanworks' bench measurement of 18-28 µs. Of 94 planted mistakes that change behaviour, the rules caught 45 (48%) and compiler warnings plus static analysis 11 (12%). (An earlier version said 45 of 48, 94%: that count missed changes in commands the comparison never sent. Corrected 2026-12-21.) Details: `other_devices/PULSEPAL_RESULTS.md`.

19 more rules, written on 2026-12-21 for the commands the first 18 leave out, also hold. They are not blind. On 148 new planted mistakes that change behaviour, all 37 rules together caught 135 (91%), the first 18 alone 63 (43%), and the tools 4 (3%).
