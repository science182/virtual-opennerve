"""The 14 frozen rules (../STIMJIM_RULES_FROZEN.md), each run on Stimjim's unmodified firmware. Prints one line per rule."""
import random, sys
from stimjim import run, segments, output, UA, MV

def pulses(cmd, t_run=500, after=20_000, extra=()):
    return run([(0, "serial", cmd), *extra, (t_run, "serial", "T0")], after=after)

def r1():
    bad = []
    for ua in (0, 1000, 3330, 3333, -3333, 3334, 5000, 40000, -40000):
        o, rows, _, rc = pulses(f"S0,1,3,1000,1000; {ua},0,100")
        peak = max(abs(s[3]) for s in segments(rows, 0, 0, 3000))
        if peak > 3333.5 or rc: bad.append(f"{ua} uA asked: {peak:.0f} uA out")
    return bad

def r2():
    bad = []
    for mv in (0, 5000, 15000, -15000, 15001, 20000, -40000):
        o, rows, _, rc = pulses(f"S0,0,3,1000,1000; {mv},0,100")
        peak = max(abs(s[3]) for s in segments(rows, 0, 0, 3000))
        if peak > 15000.5 or rc: bad.append(f"{mv} mV asked: {peak:.0f} mV out")
    return bad

def r3():
    bad = []
    for durs in ((20,), (20, 20), (100, 50, 5000), tuple(range(20, 220, 20))):
        amps = [(-1) ** i * (100 + 50 * i) for i in range(len(durs))]
        cmd = "S0,1,3,20000,20000" + "".join(f"; {a},0,{d}" for a, d in zip(amps, durs))
        _, rows, _, _ = pulses(cmd, after=30_000)
        seg = [s for s in segments(rows, 0, 0, 30_000) if s[2] == 1 and abs(s[3]) > 1][:len(durs)]
        got = [round(s[1], 2) for s in seg]
        if any(abs(g - d) > 0.5 for g, d in zip(got, durs)) or len(got) != len(durs): bad.append(f"asked {durs}, got {got}")
    return bad

def r4():
    bad = []
    for period in (250, 1000, 3000, 50_000):
        _, rows, _, _ = pulses(f"S0,1,3,{period},{4 * period}; 500,0,50", after=5 * period + 2000)
        starts = [s[0] for s in segments(rows, 0, 0, 6 * period + 2000) if s[2] == 1 and s[3] > 1]
        gaps = {round(b - a, 2) for a, b in zip(starts, starts[1:])}
        if gaps != {float(period)}: bad.append(f"period {period}: starts every {sorted(gaps)}")
    return bad

def r5():
    bad = []
    for period, dur in ((1000, 5000), (1000, 5500), (3000, 1000)):
        _, rows, _, _ = pulses(f"S0,1,3,{period},{dur}; 500,0,100", after=dur + 10_000)
        on = [s for s in segments(rows, 0, 0, dur + 10_000) if s[2] == 1 and s[3] > 1]
        last_end = on[-1][0] + on[-1][1] - 500
        tail = output(rows, 0, dur + 9_000)
        if last_end > dur + 0.5 or tail[1] != 0: bad.append(f"period {period}, duration {dur}: last pulse ends at {last_end:.0f} us, then {tail}")
    return bad

def r6():
    bad = []
    for n in (10, 11, 30):
        cmd = "S0,1,3,100000,100000" + "; 100,0,20" * n
        o, rows, _, rc = pulses(cmd)
        stored = o.count(" usec      100uA")
        if rc or "ERROR: AddressSanitizer" in o: bad.append(f"{n} stages: crash")
        elif n <= 10 and stored != n: bad.append(f"{n} stages: {stored} stored")
        elif n > 10 and stored: bad.append(f"{n} stages accepted ({stored} stored)")
    return bad

def r7():
    bad = []
    for cmd in ("S100,1,1,1000,1000; 100,100,100", "S-1,1,1,1000,1000; 100,100,100", "S999", "T100", "R0,100", "U200", "T99999999999999999999"):
        o, rows, _, rc = run([(0, "serial", cmd)])
        if rc or "AddressSanitizer" in o: bad.append(f"{cmd}: crash")
        if any(r[1] in (0, 1) or r[2] in (0, 1) for r in rows if r[0] > 0): bad.append(f"{cmd}: output turned on")
    return bad

def r8():
    bad = []
    for mode in (2, 3):
        o, rows, _, _ = run([(0, "serial", "M1,0"), (100, "serial", "V1,5000"),
                             (200, "serial", f"S0,1,{mode},2000,4000; 500,800,100"), (400, "serial", "T0")], after=8000)
        during = output(rows, 1, 450)
        if during[1] != 0: bad.append(f"mode {mode} on ch1 after M1,0 + V1,5000: ch1 delivers {during[1]:.0f} {'mV' if during[0] == 0 else 'uA'} (mode {during[0]}) during the train")
    o, rows, _, _ = pulses("S0,1,3,2000,4000; 500,800,100")
    if output(rows, 1, 520)[1] != 0: bad.append("mode 3 from boot: ch1 delivers output")
    return bad

def r9():
    _, rows, _, _ = pulses("S0,1,1,2000,2000; 500,-700,100")
    a, b = output(rows, 0, 550)[1], output(rows, 1, 550)[1]
    return [] if abs(a - 500) < 1 and abs(b + 700) < 1 else [f"ch0 {a:.0f}, ch1 {b:.0f}"]

def r10():
    o, rows, _, _ = run([(0, "serial", "S0,1,3,2000,2000; 500,0,100"), (300, "serial", "S0"), (600, "serial", "T0")])
    return [] if o.count("500uA") >= 2 and abs(output(rows, 0, 650)[1] - 500) < 1 else ["S0 changed the train"]

def r11():
    bad = []
    S = [(0, "serial", "S1,1,3,2000,2000; 500,0,100"), (100, "serial", "S2,1,3,2000,2000; -500,0,100")]
    o, rows, notes, _ = run(S + [(200, "serial", "R0,1"), (1000, "edge", 0, "rise")], after=5000)
    if not any(abs(s[3] - 500) < 1 for s in segments(rows, 0, 1000, 4000)): bad.append("R0,1 + rising edge on input 0: train 1 did not run")
    o, rows, notes, _ = run(S + [(200, "serial", "R1,2,1"), (1000, "edge", 1, "fall")], after=5000)
    ran = any(abs(s[3] + 500) < 1 for s in segments(rows, 0, 1000, 4000))
    if not ran: bad.append(f"R1,2,1 + falling edge on input 1: train 2 did not run; firmware replied {[l for l in o.splitlines() if 'IN1' in l]}; {[n[1] for n in notes]}")
    o, rows, notes, _ = run(S + [(200, "serial", "R0,1"), (1000, "edge", 0, "fall")], after=5000)
    if any(abs(s[3] - 500) < 1 for s in segments(rows, 0, 1000, 4000)): bad.append("R0,1: a falling edge started the train")
    return bad

def r12():
    _, rows, _, _ = pulses("S0,1,1,2000,2000; 0,0,100")
    codes = [r[3:5] for r in rows if 500 < r[0] < 600]
    return [] if codes and all(c == (11, 8) for c in codes) else [f"0 uA sent as codes {set(codes)}"]

def r13():
    _, rows, _, _ = pulses("S0,1,1,1000,3000; 700,-700,100", after=5000)
    gap = [output(rows, ch, t)[1] for ch in (0, 1) for t in (700, 1200, 1500, 2300)]
    return [] if all(g == 0 for g in gap) else [f"gap output {gap}"]

def r14():
    rnd, bad = random.Random(14), []
    junk = ["", "S", "S0,", "S0,9,9,1,1", "S0,1,1,0,0", "S0,1,1,-5,10", "T", "R", "R9,9,9", "V0,999999999999", "A1,-99999", "M2,2",
            "S0,1,1,1000,1000;" + ";" * 50, "S0,1,1,1000,1000; 1,2", "x" * 1500, "S0,1,1,4294967295,4294967295; 1,1,4294967295",
            "S5,1,1,1000,1000; 3333,-3333,500; -3333,3333,500", "W1", "W0", "E9,9", "D", "B junk", "\t S 0 , 1"]
    junk += ["".join(rnd.choice("STRUVAEMBCDXW0123456789,;- ") for _ in range(rnd.randrange(1, 80))) for _ in range(150)]
    ev = [(0, "serial", "S3,1,3,1000,1000; 123,0,100")] + [(100 + 50 * i, "serial", j) for i, j in enumerate(junk)] + [(100 + 50 * len(junk) + 100, "serial", "S3")]
    o, rows, _, rc = run(ev, after=100_000)
    if rc or "AddressSanitizer" in o: bad.append("crash: " + o[o.find("ERROR"):][:150])
    if "123uA" not in o.split("Parameters for PulseTrain[3]")[-1]: bad.append("train 3 changed by junk")
    return bad

if __name__ == "__main__":
    for i, rule in enumerate((r1, r2, r3, r4, r5, r6, r7, r8, r9, r10, r11, r12, r13, r14), 1):
        try: found = rule()
        except Exception as e: found = [f"check failed: {type(e).__name__} {e}"]
        print(f"rule {i:2d}: {'ok' if not found else 'BROKEN'}", *found, sep="\n   " if found else " ", flush=True)
