# Pulse Pal 3: rules 19-37, frozen before they were run or scored

Written 2026-12-21 from `PROTOCOL.md` at `47c7419` (v22). They cover what rules 1-18 left out, mostly computer
commands, after the first score showed the gap (45 of 94 planted mistakes, 20 of 60 in the command code).

**Not blind, unlike rules 1-18.** Parts of the firmware had been read by then, and so had the list of the first 120
planted mistakes and which were missed. So the first 120 cannot score these rules. The score comes from new mistakes:
drawn at random after this commit and after the checking code is committed, leaving out the first 120.
What counts as "changes behaviour" is decided by `audit/pulsepal_wide.py`, already committed (`ac62906`), or a rule catching it.

Units, tolerance and channel numbering are as in `PULSEPAL_RULES_FROZEN.md`.

19. **Four ways to program agree.** The same valid set sent with op 73, with op 74s, with op 91s and with op 92
    replies 1 every time, reads back exactly (op 93: 178 bytes, in the documented order), and plays the same.
20. **Refused values in whole sets.** Ops 73, 91 and 92 with a phase of 0, or a monophasic inter-pulse interval of 0,
    reply 0 and set that value to 1 cycle. A custom train ID of 5, a trigger mode of 4 or a flag byte of 2 replies 0.
    An op 91 with an unknown code replies 0. The next command works (after 100 ms of quiet for the unknown code).
21. **Time units.** After op 72, op 94 reports 50 us, a time t sent with ops 73, 74, 75, 91, 92 or 95 plays as 5t
    cycles, and op 93 sends times divided by 5, to the nearest. A product above 2^32 - 1 is held at 2^32 - 1.
    Op 103 goes back to device cycles, and op 81 to 50 us.
22. **Fixed voltage.** Op 79 puts the DAC code on that output (1-4) and no other, and replies 1. Channels 0 and 5 reply 0
    and change nothing.
23. **Continuous loop.** Op 82 with state 1 makes a parametric train play past its duration until stopped. Channels 0 and 5
    and state 2 reply 0. A custom train that does not loop ignores the mode.
24. **Settings files.** Op 90 saves, loads and deletes, replying 1. A load brings back every parameter saved (op 93), except
    continuous loop. Op 85 sends the current file in the documented layout. Loading or deleting a missing file replies 0 and
    changes no parameter; so do operations 0 and 4. Deleting the current file makes `default.pps` current.
25. **Calibration.** Op 96 replies 1 for channels 0-3 and 0 for channel 4, and the next command works.
26. **Card format.** Op 97 with a wrong key sends nothing and erases nothing. With `WIPE` it sends text whose last line
    has `!` and ends in CR LF, then 1; saved files are gone, and the default parameters are loaded.
27. **Screen saver.** Op 99 replies 1 for state 0 or 1 with a timeout of 1 or more, and 0 for state 2 or a timeout of 0.
28. **Small replies.** Op 100: 1 byte, 0 on a board that grounds no revision pin. Op 102: a length byte, then that many
    characters, the USB serial number. Op 87: 1 byte, the pin's state. Op 104 with 0: a single 0.
29. **Screen text.** Op 78 shows its characters, those after a 254 on the second line. Op 89 shows "NAME Connected".
    Op 81 stops all channels and brings back the device's own title.
30. **Four separate custom trains.** Op 75 loads train 1 and op 76 train 2; op 95 loads any of the four (index 0-3) and
    refuses 4. Each channel plays the train its ID names.
31. **Custom bursts.** With custom train target 1, a burst of the channel's pulses plays at each time, every pulse at that
    burst's voltage, for the burst duration. A burst whose time comes during the one before is dropped. A looping train
    starts again as its last burst ends.
32. **Custom waveform.** A monophasic custom pulse whose next pulse starts no later than its phase 1 ends holds its
    voltage until the next pulse's time.
33. **Param sync, the rest.** With either trigger channel in param sync mode: ops 74 and 91 act at once; a later op 92
    replaces the stored one; an edge with nothing stored does nothing; an op 95 train is stored, and plays only after the
    edge; leaving the mode discards the stored set.
34. **Cut-short sets.** Ops 73, 91 and 92 cut short reply 0 and enter comm failure; edges and soft triggers then play
    nothing. After a click the default parameters are loaded, commands work again, and op 101 counts 1 comm failure.
35. **Default parameters.** At startup op 93 reads the documented defaults on all four channels.
36. **Channel bits and links.** For every combination of the 4 bits, op 77 starts exactly those channels, in the same cycle, and
    op 98 stops exactly those; op 101 reports the playing bits and one start for each. Each of the 8 trigger links starts
    exactly its own output.
37. **Channels do not affect each other, and bursts need both times.** Four channels with different settings play
    together exactly what each plays alone. A burst duration or burst interval of 0 plays the train without bursts.
