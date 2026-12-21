"""Does each train deliver as much charge one way as the other? Follow-up to gap_rules.py one_sided_ramp (2026-12-21), exploratory.

A half-cycle counts only if the current source is on an electrode and another electrode is a sink. Current is worked out from the
converter voltage with the firmware's own mirror equation. Net charge is in units of one full-strength pulse; + is anode-first.
Not modelled: the passive discharge between pulses (both electrodes to ground), which would remove some of any imbalance.
Usage: python audit/train_balance.py"""
import csv, pathlib, sys
import numpy as np
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "firmware_check"), str(ROOT)]
from rules import Stimulator, dac_mv                                                    # noqa: E402
MA = np.linspace(0, 5.2, 2000); MV = np.array([0] + [dac_mv(x) for x in MA[1:]])


def trains(up, down, on, off, hz, n=4, mA=1.0, root=None):
    s = Stimulator(SP05=up, SP06=down, SP07=on, SP08=off, SP04=hz, SP02=mA, SP13=5, SP03=100 if hz > 500 else 500)
    P = 2 * hz * (on + off)
    r = s.run(n * P + 1)
    if r is None: return None
    e, amp = r[:, 0, 1:6], np.interp(r[:, 0, 6], MV, MA) / mA
    flows = (e == 1).any(axis=1) & (e == -1).any(axis=1)
    q = np.where(flows, np.where(e[:, 1] == 1, 1, -1), 0) * amp                          # anode is CH2 by default
    return q, P


def nets(q, P, n=4): return [round(float(q[k * P + (k > 0):(k + 1) * P + 1].sum()), 3) for k in range(n)]


if __name__ == "__main__":
    rows = []
    for hz in (1, 5, 7, 20, 30, 100, 300):
        for up in (0, 1, 2, 5):
            for down in (0, 1, 2, 5):
                for on, off in ((10, 10), (10, 90), (20, 0)):
                    q, P = trains(up, down, on, off, hz)
                    rows.append(dict(hz=hz, up=up, down=down, on=on, off=off, **{f"train{i + 1}": x for i, x in enumerate(nets(q, P))}))
    with open(ROOT / "results/train_balance.csv", "w", newline="") as f:
        w = csv.DictWriter(f, rows[0]); w.writeheader(); w.writerows(rows)
    print("largest |net charge| of trains 2-4, in full pulses, over 7 rates and 3 train lengths:")
    print("ramp up\\down " + "".join(f"{d:>8} s" for d in (0, 1, 2, 5)))
    for up in (0, 1, 2, 5):
        print(f"{up:>10} s " + "".join(f"{max(max(abs(r[f'train{k}']) for k in (2, 3, 4)) for r in rows if r['up'] == up and r['down'] == d):>10.3f}" for d in (0, 1, 2, 5)))
    print("first train:"); 
    for up in (0, 1, 2, 5):
        print(f"{up:>10} s " + "".join(f"{max(abs(r['train1']) for r in rows if r['up'] == up and r['down'] == d):>10.3f}" for d in (0, 1, 2, 5)))
    for c in ((0, 0, 10, 10, 5), (0, 0, 10, 10, 7), (2, 2, 10, 90, 5)):
        q, P = trains(*c); N = 2 * c[4] * c[2]
        print(c, "nets", nets(q, P), "| train 1 starts", q[:3].round(2), "| train 2 starts", q[P - 1:P + 4].round(2), "ends", q[P + N - 3:P + N + 3].round(2))
