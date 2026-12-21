# Pulse Pal 3 (Sanworks): blind test results

**Protocol.** 18 rules were written from `USING.md` and `PROTOCOL.md` only and committed (`1675839`, 2026-12-19 19:38 EST) before any firmware source file was opened (`PULSEPAL_RULES_FROZEN.md`). The rules were not changed afterwards. Firmware v22 (`sanworks/PulsePal-Firmware` `47c7419`, 2026-11-10, Pulse Pal 3 build, 10 µs timer) then ran unmodified on a simulated Teensy 4.1 (`pulsepal/core/`): the FlexPWM3 timer and its hardware LDAC latch, the AD5754R DAC, the inverted trigger inputs with their edge latches, USB serial, microSD, EEPROM and the screen's text. The one change to the firmware's text is a barrier instruction, `dsb`, which AArch64 spells `dsb sy`.

**Result: all 18 rules hold** (`results/pulsepal_rules.txt`).

**Is the simulation faithful?** An independent check: from a TTL edge to the output, the simulation gives 17.6-27.2 µs depending on where the edge falls in the 10 µs cycle. Sanworks measured 18-28 µs on a real Pulse Pal 3 (`USING.md`). The simulator was built from the code, not from that number.

**Are the rules able to fail?** 120 single-line mistakes were planted at random in the playback and command code (`plant_pulsepal.py`, seed 2026). 117 compiled, and 94 of them change what the device does. The rules caught **45 of 94 (48%)**; `clang -Wall -Wextra` plus `clang --analyze` caught **11 (12%)**.

| Where the mistake was | Change behaviour | Rules caught | Tools caught |
|---|---|---|---|
| Pulse playback (`Playback.ino`) | 34 | 25 (74%) | 4 (12%) |
| Computer commands (`USBOps.ino`) | 60 | 20 (33%) | 7 (12%) |

**Correction (2026-12-21).** This file first said 45 of 48 (94%), tools 6 of 48 (13%). That was wrong. A mistake counted only if a rule caught it or a "behaviour fingerprint" changed, and the fingerprint sent just six kinds of command. Mistakes in any other command were filed as "no effect". `audit/pulsepal_wide.py` sends every command except the debug pin write (op 86), with good, refused and cut-short data, in 65 scenarios. It found 46 more mistakes that change behaviour, all missed by the rules. The rules and their catches did not change.
- The wider check was written after seeing the list of mistakes, so it isn't blind. It can only lower the rules' score.
- At least 5 of the 49 misses show up only when a command is refused or cut short.
- Shifts of 20 us or less are ignored. Counting those too, it is 45 of 97 (46%). Counting every mistake that compiled, 45 of 117 (38%).
- LEDs are not watched, and the joystick test (op 104) is only sent its refused value.
- No false alarms: the simulation repeats exactly and the unchanged firmware breaks no rule, so each catch is a real difference. 4 of the 45 are ones the wider check doesn't see.
- Most misses are in commands no rule covers: setting one parameter on all channels (op 91), the older set-everything command (op 73), settings files (op 90), and small commands.

**Checks fixed after the first run.** The first run reported 6 rules broken. All six were mistakes in the checking code, not in the firmware, and were fixed before the run reported here; the rules' text is unchanged:
- rules 4, 12 and 13 measured "the output's last change", which is not the end of a train when the output is already at rest;
- rule 6 compared two soft-triggered runs, whose start varies by 1-2 cycles with the main loop's timing (a USB latency `USING.md` itself describes); it now times the delay from a TTL edge;
- rule 16 used one voltage for touching pulses, which made them look like one;
- rule 18's random generator built an invalid command, and its check counted pulses played before the 100 ms read timeout.

**What this shows.** A well-specified, carefully maintained device with no disagreement between documentation and code found, and a check that catches about half of the mistakes planted in it: most of those in pulse playback, few of those in commands the rules don't cover. "All 18 rules hold" therefore says little about those commands. Simulation only: instant USB transfers, an ideal DAC and no analog behaviour.
