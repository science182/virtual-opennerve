# Virtual OpenNerve

A simulated OpenNerve IPG, so people without a board can develop and test against the real packet protocol.

**Simulation only.** It never talks to a stimulator, its signals are synthetic, and it is not evidence that anything is safe for use on animals or people.

```bash
pip install numpy pytest
python -m vnerve record demo.csv --seconds 30 --stim 10 20 --loss 0.08 --jitter-ms 12
python -m vnerve check demo.csv
python -m pytest
```

## What it does

- Speaks the IPG's packet format: CRC, status codes, login-first rule, sensor streaming, stim on/off, battery, impedance and clock
- Numbers sensor packets the way the firmware does (first packet is 1, then up to 99, then 0)
- Drops packets on purpose and delays timestamps, so analysis code can be checked against a known answer
- Writes recordings in the CSV format proposed in OpenNerve-Windows-App PR #31

## What it does not do yet

- Connect to ONrecorder. It runs inside Python only; a serial or BLE link is the next step.
- Check the login signature. It only checks the message length.
- Model the analog front end, the radio, power, therapy schedules, the accelerometer, logs, or firmware updates
- Match a real board in testing. The rules were read from the Gen2 firmware source, not measured.
