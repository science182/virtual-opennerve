# Audit script, run from virtual-opennerve/. Re-run 2026-12-18; see ~/opennerve/AUDIT.md.
import sys; sys.path[:0]=['firmware_check','.']
import random,numpy as np
from firmware import NerveBlock as N
from block_rules import charge,pauses
from rules import dac_mv
random.seed(11); bad=over=unb=skip=0; w=0; M=500
for k in range(M):
    a,b=random.randrange(2,51)/10,random.randrange(2,41)/20
    c=dict(SP02=a,SP13=5,SP15=b,SP03=random.randrange(100,1001,50),SP04=random.randrange(1,101),SP17=random.randrange(5,151)/10,SP05=random.randrange(0,6),SP06=random.randrange(0,5),SP07=10,SP08=random.choice([0,10]),SP18=random.randrange(1,11),SP19=random.randrange(1,11))
    s=N(**c); s.delay(random.choice([0,10,30])); r=s.run(70); n=s.link(); bad+=n[2]>0 or n[1]>0
    over+=r['dac1'].max()>dac_mv(a)+2 or r['dac2'].max()>dac_mv(b)+2
    st,_=pauses(r,c['SP19'])
    if len(st)<3: skip+=1; continue
    p,q=charge(r,st[0],st[-1]); e=abs(p-q)/(p+q); w=max(w,e); unb+=e>.01
print('settings',M,'lost/mixed',bad,'above set strength',over,'unbalanced',unb,'worst',w,'not measured',skip)
