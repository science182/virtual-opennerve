"""The planted-mistake scores quoted in the write-ups match the saved results."""
import csv
import pathlib

ROOT = pathlib.Path(__file__).parent.parent


def test_pulsepal_score():
    rows = [r for r in csv.DictReader(open(ROOT / "results/pulsepal_wide.csv")) if r["result"] != "does not compile"]
    real = [r for r in rows if "yes" in (r["changes_behaviour"], r["wide_loose"])]
    score = len(rows), len(real), sum(r["result"] == "caught" for r in real), sum(r["tools"] == "caught" for r in real)
    assert score == (117, 94, 45, 11)
    assert "45 of 94 (48%)" in (ROOT / "other_devices/PULSEPAL_RESULTS.md").read_text()


def test_opennerve_scores():
    wide = {r["id"] for r in csv.DictReader(open(ROOT / "results/wide_fingerprint.csv")) if r["changes_at_wide_settings"] == "yes"}
    for half, want in (("final", (370, 311, 16)), ("new", (377, 258, 35))):
        rows = [r for r in csv.DictReader(open(ROOT / f"results/planted_{half}.csv")) if r["result"] != "does not compile"]
        real = [r for r in rows if r["changes_behaviour"] == "yes" or r["id"] in wide]
        assert (len(real), sum(r["result"] == "caught" for r in real), sum(r["tools"] == "caught" for r in real)) == want


def test_pulsepal_fresh_score():
    rows = {(r["file"], r["line"], r["new"]): r for r in csv.DictReader(open(ROOT / "results/pulsepal_fresh.csv")) if r["result"] != "does not compile"}
    real = [r for r in rows.values() if r["changes_behaviour"] == "yes"]
    assert (len(rows), len(real), sum(r["result"] == "caught" for r in real), sum(bool(r["rules_1_18"]) for r in real), sum(r["tools"] == "caught" for r in real)) == (196, 148, 135, 63, 4)


def test_strict_tool_scores():
    rows = [r for r in csv.DictReader(open(ROOT / "results/stronger_tools.csv")) if r["real"] == "yes"]
    got = {}
    for s in dict.fromkeys(r["set"] for r in rows):
        mine = [r for r in rows if r["set"] == s]
        got[s] = (len(mine), sum(r["strict"] == "caught" for r in mine), sum("caught" in (r["strict"], r["result"]) for r in mine))
    assert got == {"OpenNerve tune": (357, 80, 325), "OpenNerve final": (370, 70, 324), "OpenNerve new": (377, 65, 265),
                   "Pulse Pal first": (94, 20, 55), "Pulse Pal fresh": (148, 17, 136)}
