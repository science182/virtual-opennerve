# Virtual OpenNerve

A simulated OpenNerve IPG, so people without a board can develop and test against the real packet protocol.

**Simulation only.** It never talks to a stimulator, its signals are synthetic, and it is not evidence that anything is safe for use on animals or people.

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
