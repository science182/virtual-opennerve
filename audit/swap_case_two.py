# Audit script, run from virtual-opennerve/. Re-run 2026-12-18; see ~/opennerve/AUDIT.md.
import sys; sys.path[:0]=["firmware_check","."]
import numpy as np
from firmware import NerveBlock
# sine scale: what dac2 peak does sine 1 mA / 2 mA give with defaults?
for mA in (0.5,1,2):
    r=NerveBlock(SP15=mA).run(2); print("sine",mA,"mA -> dac2 peak mV",r["dac2"].max())
for d in (0,10,20,40):
    s=NerveBlock(SP02=5,SP13=5,SP03=800,SP04=10,SP15=1,SP17=6.1); s.delay(d); r=s.run(60)
    t=r["t"]; v=r["dac2"]; hi=v>=2000
    # durations of dac2 >= 2000 mV
    runs=[]; i=0
    while i<len(v):
        if hi[i]:
            j=i
            while j<len(v) and hi[j]: j+=1
            end=t[j] if j<len(t) else t[-1]; runs.append(end-t[i]); i=j
        else: i+=1
    print("delay",d,"link",s.link(),"dac2 max",v.max(),"times >=2000mV:",len(runs),"longest us",max(runs) if runs else 0)
