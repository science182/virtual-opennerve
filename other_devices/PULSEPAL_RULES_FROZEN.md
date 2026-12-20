# Pulse Pal 3 (firmware v22): rules frozen before reading the code

Written 2026-12-19 from the documentation only:
- `sanworks/PulsePal` `USING.md` at `d1a1a58`
- `sanworks/PulsePal-Firmware` `PROTOCOL.md` at `47c7419` (v22, 2026-11-10)

No firmware source file (`*.ino`, `*.h`, `*.cpp`) had been opened when this file was committed.
The rules will not be changed after this commit. Anything learned later goes in a separate
results file, with the rule left as written.

Target: the Pulse Pal 3 build (Teensy 4.1, 10 µs timer cycle), run unmodified on a simulated
board, driven over its USB serial protocol and two trigger inputs. Observed: every DAC write,
with its time in timer cycles, every reply byte, and memory errors (AddressSanitizer).

"Cycle" means one 10 µs timer cycle. Times below are sent with op 103 (device cycles). A timing
rule allows ±1 cycle unless it says otherwise. Voltages are DAC codes (32768 = 0 V).

## Connection and limits
1. **Handshake and info.** Op 103 replies `75` and firmware version 22 (uint32). Op 94 replies
   hardware version, a time unit of 10 µs, 4 custom trains and 10000 pulses per train.
2. **Defaults.** After startup every output rests at 0 V. No output is linked to a trigger
   channel: a rising edge on trigger channel 1 or 2 changes no output, and op 101 counts the edge
   with 0 channel starts.

## Pulse shapes
3. **Monophasic train.** A soft trigger (op 77) starts the train in the next cycle. Pulses of
   phase 1 voltage last `phase1_duration` cycles, one every `phase1_duration +
   inter_pulse_interval` cycles, with the output at the resting voltage in between.
4. **Biphasic pulse.** Phase 1, then the resting voltage for `inter_phase_interval`, then phase 2
   for `phase2_duration`, then the resting voltage for `inter_pulse_interval`.
5. **Train end.** Nothing plays after `pulse_train_delay + pulse_train_duration`. A monophasic
   pulse running at the end is cut short. A biphasic pulse starts only if it can end by the end
   of the train (it may end in the train's last cycle).
6. **Delay.** The first pulse starts `pulse_train_delay` cycles after the train starts.
7. **Bursts.** With a burst duration above 0, pulses play only within bursts, separated by
   `inter_burst_interval` at the resting voltage, and a pulse (phase 1, or a whole biphasic
   pulse) starts only if it ends before its burst does.
8. **Resting voltage.** A new resting voltage appears on an idle channel at once, and is the
   output between pulses and after the train ends.

## Commands and checks
9. **Zero times refused.** Op 74 with a phase 1 or phase 2 duration of 0, or a monophasic
   inter-pulse interval of 0, replies 0, and the value becomes 1 cycle. A biphasic channel
   accepts an inter-pulse interval of 0 and plays its pulses back to back.
10. **Bad commands are rejected cleanly.** A channel number of 0 or 5, a trigger mode above 3, a
    custom train ID above 4, or a byte parameter above 1 replies 0 and changes nothing, and the
    command's data is not read as the next command: a valid command sent straight after works.
    An unknown parameter code replies 0, and a valid command sent after 100 ms of quiet works.
11. **Playing channels ignore soft triggers; stops stop.** Op 77 to a channel that is playing,
    or in its delay, changes nothing. Op 98 or op 80 returns the channels to the resting voltage
    and cancels a soft trigger not yet started.
12. **Changes during playback.** A new phase 1 voltage or duration sent with op 74 during a train
    changes the pulses of that train from the next pulse on. A new pulse train duration does not
    change the end of the train already playing, and applies to the next one.

## Triggers
13. **Trigger modes.** With output 1 linked to trigger channel 1: in normal mode an edge during
    the train is ignored; in toggle mode an edge during the train stops it; in gated mode the
    train plays only while the input is high and stops at its falling edge.
14. **Status counters.** Op 101 replies 29 bytes: playing channels, rising edges per trigger
    channel, starts per output channel, comm failures. It counts from the previous op 101. An
    edge that a playing channel ignores counts as an edge and not as a start.

## Custom trains
15. **Custom pulse train.** Op 95 with times and voltages: the channel with that custom train ID
    plays a pulse of each voltage at each time (plus any delay), lasting its `phase1_duration`.
    A train that does not loop plays all its pulses and ends, whatever the train duration. An
    empty train (count 0) is refused with 0.
16. **Custom details.** Phase 2 of a biphasic custom pulse is the pulse's voltage mirrored about
    0 V. A biphasic custom pulse whose time comes during the one before is dropped, and the
    pulses after it play at their own times. A looping train repeats with a period of its last
    time plus that pulse's duration, until the train duration ends. Loading a train (outside
    param sync mode) stops the channels playing it.

## Param sync
17. **Param sync.** With trigger channel 2 in param sync mode, op 92 is stored, not applied: the
    outputs do not change. A rising edge on trigger channel 2 applies it; it starts no output.
    A channel playing at that edge finishes its train on the old parameters and takes the new
    ones when the train ends.

## Robustness
18. **Partial and junk commands.** A parameter op cut short (no byte for 100 ms) changes no
    parameter, the device enters comm failure, and the outputs go to their resting voltages.
    Random bytes, truncated commands and out-of-range values cause no memory error under
    AddressSanitizer and no output outside the DAC's range.
