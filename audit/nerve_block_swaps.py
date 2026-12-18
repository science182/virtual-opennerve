# Audit script, run from virtual-opennerve/. Re-run 2026-12-18; see ~/opennerve/AUDIT.md.
import sys; sys.path[:0]=['firmware_check','.']
import numpy as np, random
from firmware import NerveBlock as N
from vnerve.parameters import VALUES
print({k:VALUES[k] for k in ('SP02','SP13','SP15','SP16','SP17')})
for m in (.5,1,1.7,2): print('sine',m,'mA -> DAC',N(SP15=m).run(1)['dac2'].max(),end='; ')
for m in (.2,.5,1,2,5): print('pulse',m,'->',N(SP02=m,SP13=5).run(8,block=False)['dac1'].max(),end='; ')
print()
fs=[round(x/10,1) for x in range(5,151)]
for L in (0,5,10,20,40):
    out=[]
    for f in fs:
        s=N(SP17=f,SP18=10,SP19=10); s.delay(L); s.run(101); n=s.link(); 
        if n[2]: out.append(f)
    print('delay',L,'default except sine freq: frequencies with a wrong value',len(out),'of',len(fs),out[:12])
random.seed(3)
C=[dict(SP03=random.randrange(100,1001,50),SP04=random.randrange(1,101),SP17=random.choice(fs),SP05=random.randrange(0,11),SP06=random.randrange(0,11),SP07=random.choice([30,60]),SP08=30,SP18=random.randrange(1,31),SP19=random.randrange(0,31)) for _ in range(500)]
for L in (0,5,10,20,40):
    k=d=0
    for c in C:
        s=N(**c); s.delay(L); s.run(61); n=s.link(); k+=n[2]>0; d+=n[1]>0
    print('delay',L,'random settings: wrong value',k,'dropped',d,'of 500')
c=dict(SP03=1000,SP17=10)
for L in (0,10,40):
    s=N(**c,SP15=2); s.delay(L); r=s.run(9); print('1000us/5Hz/10Hz delay',L,'link',s.link(),'dac1 during plateau',np.unique(r['dac1'][(r['t']>3e6)&(r['t']<7e6)]),'max',r['dac1'].max())
