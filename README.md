# Virtual OpenNerve

Runs real, unmodified firmware from open-source neural stimulators on simulated hardware, then checks it against written safety rules. It started as a simulated [OpenNerve](https://github.com/CARSSCenter/OpenNerve-Implantable-Pulse-Generator) IPG, so people without a board can develop against the real packet protocol. It has also been used on four other stimulators.

**Simulation only.** It never talks to a stimulator, and it is not evidence that anything is safe for use on animals or people. What it finds are predictions until a real board confirms them: see [FINDINGS.md](FINDINGS.md).

| Device | Firmware | Result |
|---|---|---|
| OpenNerve Gen2 IPG (USC) | STM32, C | 16 + 7 rules; 12 predictions; rules caught 84% of planted mistakes vs 19% for clang with nearly every check on (4% on its usual settings) |
| MiniStiMo (Rice) | PSoC 4 BLE | settings lost on restart (issue #8) |
| RodentDBS (Rice) | MSP430 | stuck pulse after a mistimed update (issue #8) |
| Stimjim (Open Ephys) | RP2354B, two cores | blind test: 12 of 14 rules written beforehand hold |
| Pulse Pal 3 (Sanworks) | Teensy 4.1, C++ | blind test: all 18 rules written beforehand hold; they caught 48% of planted mistakes vs 21% for clang with nearly every check on. With 19 more rules (not blind), 91% vs 11% on a new set; simulated trigger latency matches Sanworks' bench measurement |

## Quick start

```bash
pip install numpy pytest matplotlib
./fetch_firmware.sh                      # the exact firmware versions used, into ./firmware-sources
OPENNERVE_FW=firmware-sources/OpenNerve-Implantable-Pulse-Generator OTHER_DEVICES=firmware-sources \
  STIMJIM_FW=firmware-sources/stimjim/firmware PULSEPAL_FW=firmware-sources/PulsePal-Firmware python -m pytest
```

No firmware files are included here. The result tables and candidate fixes quote short lines from the firmware they test, and those lines stay under their project's license: OpenNerve is CC BY 4.0 (CARSS Center, USC), and Pulse Pal and RodentDBS are GPL-3.0. Everything else here is MIT. Tests whose firmware isn't found are skipped. A C compiler with AddressSanitizer is needed (clang or gcc).

## Simulated OpenNerve device

```bash
pip install numpy pytest
python -m vnerve serve                        # puts a virtual device on a serial port
python -m vnerve record demo.csv --seconds 30 --stim 10 20 --loss 0.08 --jitter-ms 12
python -m vnerve check demo.csv               # reports lost packets
python -m pytest
```

On Windows, `serve` needs `pip install pyserial`, a virtual COM port pair, and `--port COM5`. That setup has not been tried yet.

## How we know it matches

`firmware_check/` compiles four unmodified files of the Gen2 firmware (commands, settings, login and connected mode) on an ordinary computer, with fake hardware underneath. The tests send the same commands to that code and to the simulator and expect identical bytes back: 20,000 random commands, plus every step of every numeric setting.

Those tests need a C compiler and a copy of `OpenNerve-Implantable-Pulse-Generator` next to this folder, or its path in `OPENNERVE_FW`. Without it they are skipped.

This covers the command logic only. Timing, radio, analog circuits and stimulation output have not been compared with a real board.

## What is simulated

- Login, settings, clock, stim on/off, schedules, battery, impedance, sensor streaming and packet numbering
- Firmware quirks, on purpose: a few settings read back one step low, and the first packet of a recording holds leftover samples
- Lost packets and late timestamps, so analysis code can be checked against a known answer

## What is not

- Login signatures (only the length is checked), the accelerometer, firmware updates and start-state changes
- Log entries (the log is always empty), BLE, power and sleep, and automatic stim schedules
- Real biology: the "response" in the signal is a made-up shape

Sensor data streams over the serial port here. On the current firmware it goes out over BLE only, and streaming over USB is still on the roadmap in `USB_COMMUNICATION.md`.

## Safety rules and planted mistakes

- `python firmware_check/rules.py` checks 16 rules on the firmware, such as "every pulse has its reverse". Set `OPENNERVE_FW` to check another copy.
- `python firmware_check/block_rules.py` checks 7 more rules for nerve-block mode.
- `firmware_check/fixes.py` holds one candidate fix per finding and applies them to a private copy.
- `python firmware_check/plant.py final` plants small mistakes one at a time and counts how many the rules notice. `new` does the same with types of mistake added later.
- `python firmware_check/figures.py` redraws `figures/`.

Everything here runs with fake hardware. Results are predictions until a real board confirms them.

## Other devices

- `other_devices/devices.py`: MiniStiMo and RodentDBS with stand-ins for the radio, timers and pins (`stubs/`).
- `other_devices/stimjim/`: a simulated RP2354B. The two cores take turns in two threads so runs are repeatable, and time is counted in 150 MHz cycles. It also simulates the DACs, ADCs, output switches and trigger inputs. `check_rules.py` holds the frozen rules, and `plant_stimjim.py` plants mistakes to check that the rules can fail.

## How this was made

Written by Sujaal Gelle with substantial AI assistance (Claude). Every number in FINDINGS.md was re-derived from a fresh run (`audit/`). Rules were committed before the results they were scored on; the commit history shows the order.

## License

MIT for the code in this repository. The firmware it runs belongs to its authors under their own licenses.
