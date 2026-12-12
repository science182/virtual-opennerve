"""python -m vnerve record out.csv --seconds 60 --stim 10 40 --loss 0.08   |   python -m vnerve check out.csv"""
import argparse

from .device import VirtualIPG
from .recording import check, record
from .server import PseudoPort, SerialPort, serve

ap = argparse.ArgumentParser(prog="vnerve", description="Virtual OpenNerve (simulation only)")
sub = ap.add_subparsers(dest="cmd", required=True)
r = sub.add_parser("record", help="make a simulated ONrecorder recording")
r.add_argument("path"); r.add_argument("--seconds", type=float, default=30)
r.add_argument("--stim", type=float, nargs=2, metavar=("ON", "OFF"))
r.add_argument("--loss", type=float, default=0.0); r.add_argument("--jitter-ms", type=float, default=0.0)
r.add_argument("--seed", type=int, default=0)
sub.add_parser("check", help="report lost packets").add_argument("path")
s = sub.add_parser("serve", help="put the virtual device on a serial port")
s.add_argument("--port", help="existing port, e.g. COM5 (default: make one; Mac and Linux only)")
s.add_argument("--loss", type=float, default=0.0); s.add_argument("--seed", type=int, default=0)
a = ap.parse_args()
if a.cmd == "record":
    lost = record(VirtualIPG(a.seed), a.path, a.seconds, a.stim, loss=a.loss, jitter_ms=a.jitter_ms, seed=a.seed)
    print(f"wrote {a.path}; {len(lost)} packets dropped on purpose")
elif a.cmd == "serve":
    port = SerialPort(a.port) if a.port else PseudoPort()
    print(f"virtual IPG (simulation only) on {port.name}; Ctrl-C to stop", flush=True)
    try:
        serve(VirtualIPG(a.seed), port, a.loss, a.seed)
    except KeyboardInterrupt:
        pass
else:
    for k, v in check(a.path).items():
        print(f"{k:24} {v:.2f}" if isinstance(v, float) else f"{k:24} {v}")
