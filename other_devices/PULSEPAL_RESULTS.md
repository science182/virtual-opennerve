# Pulse Pal 3 (Sanworks): blind test results

**Protocol.** 18 rules were written from `USING.md` and `PROTOCOL.md` only and committed (`1675839`, 2026-12-19 19:38 EST) before any firmware source file was opened (`PULSEPAL_RULES_FROZEN.md`). The rules were not changed afterwards. Firmware v22 (`sanworks/PulsePal-Firmware` `47c7419`, 2026-11-10, Pulse Pal 3 build, 10 µs timer) then ran unmodified on a simulated Teensy 4.1 (`pulsepal/core/`): the FlexPWM3 timer and its hardware LDAC latch, the AD5754R DAC, the inverted trigger inputs with their edge latches, USB serial, microSD, EEPROM and the screen's text. The one change to the firmware's text is a barrier instruction, `dsb`, which AArch64 spells `dsb sy`.

**Result: all 18 rules hold** (`results/pulsepal_rules.txt`).

**Is the simulation faithful?** An independent check: from a TTL edge to the output, the simulation gives 17.6-27.2 µs depending on where the edge falls in the 10 µs cycle. Sanworks measured 18-28 µs on a real Pulse Pal 3 (`USING.md`). The simulator was built from the code, not from that number.

**Are the rules able to fail?** 120 single-line mistakes were planted at random in the playback and command code (`plant_pulsepal.py`, seed 2026). 117 compiled; 48 changed what the device does (by the rules or by a behaviour fingerprint over 30 random settings). The rules caught **45 of 48 (94%)**; `clang -Wall -Wextra` plus `clang --analyze` caught **6 (13%)** (`results/pulsepal_planted.csv`). The 3 misses: burst handling when only one of burst duration and interval is 0; a change to a status flag's value; and the custom-waveform hold test for biphasic pulses.

**Checks fixed after the first run.** The first run reported 6 rules broken. All six were mistakes in the checking code, not in the firmware, and were fixed before the run reported here; the rules' text is unchanged:
- rules 4, 12 and 13 measured "the output's last change", which is not the end of a train when the output is already at rest;
- rule 6 compared two soft-triggered runs, whose start varies by 1-2 cycles with the main loop's timing (a USB latency `USING.md` itself describes); it now times the delay from a TTL edge;
- rule 16 used one voltage for touching pulses, which made them look like one;
- rule 18's random generator built an invalid command, and its check counted pulses played before the 100 ms read timeout.

**What this shows.** A well-specified, carefully maintained device with no disagreement between documentation and code found, and a check that is able to catch 94% of planted mistakes in it. Simulation only: instant USB transfers, an ideal DAC and no analog behaviour.
