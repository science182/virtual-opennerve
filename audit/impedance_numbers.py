# Audit script, run from virtual-opennerve/. Re-run 2026-12-18; see ~/opennerve/AUDIT.md.
import sys; sys.path[:0]=["firmware_check","."]
from firmware import Stimulator
# finding 5: dead short and 1000 ohm on CH1/CH3, both source models
for a,c in (("CH1/CH2",(1,2)),("CH1/CH3",(1,3))):
    for ohm in (1000,0):
        s=Stimulator(SP09=c[1],SP10=c[0]); print(a,ohm,"ohm reads",round(s.impedance(ohm,4200)),"(rises) /",round(Stimulator(SP09=c[1],SP10=c[0]).impedance(ohm,0)),"(stays at zero)")
s=Stimulator(SP13=5); print("1000 ohm at 5 mA test current reads",round(s.impedance(1000)))
# finding 8: which small loads give NaN
for ohm in (0,0.5,1,2,5):
    s=Stimulator(); s.therapy_starts_after_impedance_test(ohm); v=s.get("SP13"); print("load",ohm,"-> SP13",v)
