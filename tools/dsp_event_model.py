#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Piecewise-constant DAC/mute integration, without averaging across events."""
from functools import lru_cache
import sys
from qualify_card import ROOT,require
from dac_switched_model import continuous,expm,DAC_SCALE
from dac_linear_model import analog
from mixer_model import round_limit
sys.path.insert(0,str(ROOT/'work/plot-deps'))
import numpy as np
FAST_HZ=1536000
SLOTS=((0,0),(0,1),(0,3),(1,0),(1,1),(1,3),(2,0),(2,1),(2,2),(2,3))

def system(mute):
    a,b=continuous(mute);n=2 if mute else 3
    return np.array(a)[:n,:n],np.array(b)[:n]

@lru_cache(None)
def matrix(clock,cycles,mute):
    a,b=system(mute);n=len(b);extended=np.zeros((n+1,n+1));extended[:n,:n]=a;extended[:n,n]=b
    e=np.array(expm((extended*cycles/clock).tolist()))[:n]
    if not mute:return e
    out=np.zeros((3,4));out[1:,1:3]=e[:,:2];out[0]=-out[1];return out

@lru_cache(None)
def coefficients(clock,cycles,mute):return [[round(float(v)*(1<<30)) for v in row] for row in matrix(clock,cycles,mute)]

class Model:
    def __init__(self,clock,integer=False):self.clock=clock;self.integer=integer;self.state=[0]*3
    def tick(self,n,code,mute):
        m=coefficients(self.clock,n,mute) if self.integer else matrix(self.clock,n,mute)
        u=code*DAC_SCALE if self.integer else code*(5/2700)*1500/256
        result=[sum(c*x for c,x in zip(row,self.state+[u])) for row in m]
        if self.integer:
            pairs=[round_limit(v) for v in result];require(not any(c for _,c in pairs),'nominal DSP event range');result=[v for v,_ in pairs]
        self.state=list(map(int if self.integer else float,result));return self.state

def segments(events,clock,rate,count):
    """Reference intervals use samples observed at edge c for [c-1,c)."""
    require(events[0]['cycle']==1,'initial DSP event');index=0;now=0;last_boundary=0
    for k in range(count*(FAST_HZ//rate)):
        end=((k+1)*clock+FAST_HZ-1)//FAST_HZ
        while now<end:
            change=events[index+1]['cycle']-1 if index+1<len(events) else end+1
            stop=min(end,change)
            if stop>now:
                yield dict(end=stop,cycles=stop-now,code=events[index]['code'],mute=events[index]['mute'],publish=stop==end and (k+1)%(FAST_HZ//rate)==0)
                now=stop
            if now==change and index+1<len(events):index+=1
        last_boundary=end

def crosscheck():
    worst=0.0
    for mute in (False,True):
        a,b=system(mute);lam,v=np.linalg.eig(a);vi=np.linalg.inv(v)
        for clock in (50000000,28125000):
            for n in range(1,(clock+FAST_HZ-1)//FAST_HZ+1):
                e=v@np.diag(np.exp(lam*n/clock))@vi;g=np.linalg.solve(a,(e-np.eye(len(a)))@b);m=matrix(clock,n,mute)
                actual=m[1:,1:3] if mute else m[:,:3];worst=max(worst,float(np.max(np.abs(actual-e))))
                require(np.max(np.abs(m[:,3]-(np.zeros(3) if mute else g)))<1e-12,'DSP modal input response')
        if not mute:
            for hz in np.geomspace(1,1e7,181):
                direct=np.linalg.solve(2j*np.pi*hz*np.eye(3)-a,b)[2];lp,mix=analog(hz)
                require(abs(direct-lp*mix)<1e-12,'DSP independent impedance response')
    require(worst<1e-12,'DSP modal transition agreement');return worst

def emit():
    text=['// SPDX-License-Identifier: GPL-3.0-or-later','// Generated event-duration Q30 transitions; no input averaging.',
        'function automatic signed [31:0] coefficient(input muted,input [5:0] duration,input [3:0] index);']
    for clock in (50000000,28125000):
        text+=['    '+('if' if clock==50000000 else 'else if')+f' (CLOCK_HZ=={clock}) begin','        case ({muted,duration,index})']
        for mute in (False,True):
            for n in range(1,(clock+FAST_HZ-1)//FAST_HZ+1):
                m=coefficients(clock,n,mute)
                for slot,(r,c) in enumerate(SLOTS):
                    value=m[r][c];require(-(1<<31)<=value<(1<<31),'event Q30 coefficient range')
                    if value:text.append(f"            11'd{int(mute)*1024+n*16+slot}: coefficient="+(f"-32'sd{-value};" if value<0 else f"32'sd{value};"))
        text+=['            default: coefficient=0;','        endcase','    end']
    text+=['    else coefficient=0;','endfunction','function automatic [1:0] source_index(input [3:0] index);','    case(index)']
    text += [f"        4'd{i}: source_index=2'd{c};" for i,(_,c) in enumerate(SLOTS)]
    return '\n'.join(text+['        default: source_index=0;','    endcase','endfunction',''])

if __name__=='__main__':
    (ROOT/'rtl/analog/sb_dsp_event_coeffs.svh').write_text(emit(),encoding='utf-8');print('PASS DSP event matrices',crosscheck())
