# Audit script, run from virtual-opennerve/. Re-run 2026-12-18; see ~/opennerve/AUDIT.md.
import sys,time; sys.path[:0]=['firmware_check','.']
import numpy as np, random
from firmware import NerveBlock as N
def charge(r,a,b):
    t=np.append(r['t'],1e18); dt=np.clip(t[1:],a,b)-np.clip(t[:-1],a,b)
    i=((r['ch3']==2)*1.-(r['ch4']==2)*1.)*r['dac2']*dt/1e6; return i.clip(0).sum(),(-i).clip(0).sum()
res=[]
for f in [.5,.6,.7,.8,1,1.3,1.5,2,2.4,2.5,2.7,3,5,7.5,10,15]:
    for on in (1,2,3,5,10,30):
        for off in (0,1,2,5,10):
            T=1/f; phase=(.15*T+.2)%T; n=10
            s=N(SP17=f,SP18=on,SP19=off); p=on+off
            if off==0: a=(T-phase)%T+T; b=a+round(5*f)*T; n=1
            else: a=p-phase; b=a+n*p
            r=s.run(b+.1); pos,neg=charge(r,a*1e6,b*1e6); res.append((abs(pos-neg)/(pos+neg),f,on,off,round((pos-neg)/n/(r['dac2'].max()/f/np.pi),2)))
res.sort(reverse=True); z=[x for x in res if x[3]==0]; y=[x for x in res if x[3]]
print('no pauses: worst',max(z)); print('with pauses',len(y),'| >1%:',sum(x[0]>.01 for x in y),'>10%',sum(x[0]>.1 for x in y),'one-way',sum(x[0]>.99 for x in y)); print(y[:8])
w=[x for x in y if abs(x[1]*x[2]-round(x[1]*x[2]))<1e-9]; v=[x for x in y if x not in w]
print('whole number of waves in on-time:',len(w),'worst',max(w)); print('not whole:',len(v),'>1%',sum(x[0]>.01 for x in v))
print('default',[x for x in res if x[1:4]==(2.5,10,10)])
