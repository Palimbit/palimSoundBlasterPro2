#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Authored OPL load and mix branch; source scale is supplied externally."""
from functools import lru_cache
import sys
from qualify_card import ROOT,require
from mixer_model import continuous,round_limit,transfer
from dac_switched_model import expm
sys.path.insert(0,str(ROOT/'work/plot-deps'))
import numpy as np
FAST_HZ=1536000
SLOTS=((0,0),(0,2),(1,0),(1,1),(1,2))

def system():
    a,b=map(np.array,continuous());ids=[0,5];return a[np.ix_(ids,ids)],b[ids,1]

@lru_cache(None)
def matrix(clock,cycles):
    a,b=system();extended=np.zeros((3,3));extended[:2,:2]=a;extended[:2,2]=b
    return np.array(expm((extended*cycles/clock).tolist()))[:2]

@lru_cache(None)
def coefficients(clock,cycles):return [[round(float(v)*(1<<30)) for v in row] for row in matrix(clock,cycles)]

class Model:
    def __init__(self,clock,integer=False):self.clock=clock;self.integer=integer;self.state=[0]*2
    def tick(self,value,cycles):
        m=coefficients(self.clock,cycles) if self.integer else matrix(self.clock,cycles)
        values=[sum(c*x for c,x in zip(row,self.state+[value])) for row in m]
        if self.integer:
            pairs=[round_limit(v) for v in values];require(not any(c for _,c in pairs),'nominal OPL branch range');self.state=[v for v,c in pairs]
        else:self.state=list(map(float,values))
        return self.state[-1]

def crosscheck():
    a,b=system();lam,v=np.linalg.eig(a);vi=np.linalg.inv(v);worst=0.0
    for clock in (50000000,28125000):
        for n in (clock//FAST_HZ,clock//FAST_HZ+1):
            e=v@np.diag(np.exp(lam*n/clock))@vi;g=np.linalg.solve(a,(e-np.eye(2))@b)
            worst=max(worst,float(np.max(np.abs(matrix(clock,n)-np.column_stack((e,g))))))
    for hz in np.geomspace(1,1e7,181):
        direct=np.linalg.solve(2j*np.pi*hz*np.eye(2)-a,b)[1]
        require(abs(direct-transfer(hz)[1])<1e-12,'OPL branch agrees with independent loaded impedance')
    require(worst<1e-12,'OPL duration matrix agrees with independent modal solution')
    return worst

def continuous_samples(events,clock,rate,count):
    a,b=system();lam,v=np.linalg.eig(a);drive=np.linalg.solve(v,b);state=np.zeros(2);index=0;now=0;cache={};output=[]
    require(events[0]['cycle']==1,'initial source interval');level=events[0]['opl']/(1<<28)
    for k in range(count):
        end=((k+1)*clock+rate-1)//rate
        while now<end:
            change=events[index+1]['cycle']-1 if index+1<len(events) else end+1;stop=min(end,change);n=stop-now
            if n:
                if n not in cache:
                    p=np.exp(lam*n/clock);cache[n]=(p,drive*np.expm1(lam*n/clock)/lam)
                p,g=cache[n];state=p*state+g*level;now=stop
            if now==change and index+1<len(events):index+=1;level=events[index]['opl']/(1<<28)
        y=(v@state)[1];require(abs(y.imag)<1e-12,'real OPL reference');output.append(float(y.real))
    return np.array(output)

def emit():
    text=['// SPDX-License-Identifier: GPL-3.0-or-later','// Generated OPL loaded-node and mixing pole Q30 coefficients.',
        'function automatic signed [31:0] coefficient(input [2:0] index,input long_period);']
    for clock in (50000000,28125000):
        text+=['    '+('if' if clock==50000000 else 'else if')+f' (CLOCK_HZ=={clock}) begin','        if(long_period)begin']
        for long_period in (1,0):
            if not long_period:text+=['        end else begin']
            table=coefficients(clock,clock//FAST_HZ+long_period);text+=['            case(index)']
            for i,(r,c) in enumerate(SLOTS):
                value=table[r][c];require(-(1<<31)<=value<(1<<31),'OPL Q30 range')
                text.append(f"                3'd{i}: coefficient="+(f"-32'sd{-value};" if value<0 else f"32'sd{value};"))
            text+=['                default: coefficient=0;','            endcase']
        text+=['        end','    end']
    text+=['    else coefficient=0;','endfunction','function automatic [1:0] source_index(input [2:0] index);','    case(index)']
    text += [f"        3'd{i}: source_index=2'd{c};" for i,(_,c) in enumerate(SLOTS)]
    return '\n'.join(text+['        default: source_index=0;','    endcase','endfunction',''])

if __name__=='__main__':
    (ROOT/'rtl/analog/sb_opl_prefilter_coeffs.svh').write_text(emit(),encoding='utf-8');print('PASS OPL model independent checks',crosscheck())
