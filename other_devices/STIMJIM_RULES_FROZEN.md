# Stimjim rules, frozen before reading its code (2026-12-18)

Written from Stimjim's README only (commit 80aae6c, README sha256 starts d1cb7e12e1951223). Nothing under `firmware/` had been opened.
This file is committed before the code is read; the commit time is the proof. Rules are not changed after this commit.
If a rule turns out to be untestable or the README is out of date, that is reported, not quietly fixed.

Every rule is checked by running the unmodified firmware with stand-ins only for the hardware.

| # | Rule (README's words or direct consequence) | How it will be checked |
|---|---|---|
| 1 | Current mode output stays within -3.33 to +3.33 mA, whatever is asked for | ask for 0, ±1000, ±3330, ±5000, ±40000 uA; read DAC codes |
| 2 | Voltage mode stays within -15 to +15 V | same with mV |
| 3 | Each stage lasts the microseconds given, down to 20 us | 1-10 stages, 20 to 5000 us |
| 4 | A pulse starts every `period` us | several periods |
| 5 | The train stops after `duration` us, and the output returns to zero | check output after the end |
| 6 | Up to 10 stages; more than 10 is refused or cut, never overruns memory | 11-30 stages under AddressSanitizer |
| 7 | 100 pulse trains (0-99); any other number is refused without overrun | S100, S-1, S999, T100, R0,100 |
| 8 | Mode 2 (disconnected) and 3 (grounded): no output on that channel | amplitudes given anyway |
| 9 | Channels are independent: channel 0's values never appear on channel 1 | different values per channel |
| 10 | "S0" alone prints the parameters and changes nothing | compare before and after |
| 11 | Trigger: R0,1 starts train 1 on a rising edge of input 0; R1,2,1 on a falling edge of input 1; the other edge does nothing | simulated edges |
| 12 | 0 uA in current mode sends the measured current offset, so there is no steady DC | compare DAC code to the offset |
| 13 | Between pulses (after the last stage, before the next period) output is zero | read output in the gap |
| 14 | Bad input (letters, empty fields, very long lines, huge numbers) does not crash or change stored trains | fuzzed lines under AddressSanitizer |

Not rules, because the README doesn't say: what happens when stages add up to more than the period, and what a new "T" does while a train runs. These will only be described.
