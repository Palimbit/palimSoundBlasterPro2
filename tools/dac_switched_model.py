#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Ideal switched DAC/filter/mixer/coupling model, authored from circuit equations."""
import math
from dac_linear_model import analog

VOLT_BITS=28
COEFFICIENT_BITS=30
DAC_SCALE=round((5/2700)*1500/256*(1<<VOLT_BITS))
LOAD_OHMS=10000  # Explicit test termination, not an assertion about S2.

def identity(n):return [[float(i==j) for j in range(n)] for i in range(n)]
def multiply(a,b):return [[sum(x*y for x,y in zip(row,column)) for column in zip(*b)] for row in a]
def expm(a):
    n=len(a);norm=max(sum(abs(x) for x in row) for row in a)
    scale=max(0,math.ceil(math.log2(norm/.5))) if norm else 0
    a=[[x/(2**scale) for x in row] for row in a];result=identity(n);term=identity(n)
    for k in range(1,100):
        term=[[x/k for x in row] for row in multiply(term,a)]
        result=[[x+y for x,y in zip(r,t)] for r,t in zip(result,term)]
        if max(abs(x) for row in term for x in row)<1e-18:break
    else:raise RuntimeError('matrix exponential did not converge')
    for _ in range(scale):result=multiply(result,result)
    return result

def continuous(mute=False,load=LOAD_OHMS):
    # States: z=V(C51)=nodeA-y, y=V(C35), m=mixer output,
    # c=V(C42)=m-nodeAfterC42, t=V(C36)=terminated output.
    r1,r2,r3,c1,c2=39000,68000,470000,2200e-12,330e-12
    tau=10000*1000e-12;rs,cc,cs=10000,10e-6,1000e-12
    a=[[-(1/r1+1/r2)/c1,-1/(r1*c1),0,0,0],
        [1/(r2*c2),-1/(r3*c2),0,0,0],
        [0,(-10000/27000)/tau,-1/tau,0,0],
        [0,0,1/(rs*cc),-1/(rs*cc),-1/(rs*cc)],
        [0,0,1/(rs*cs),-1/(rs*cs),-(1/rs+1/load)/cs]]
    b=[1/(r1*c1),0,0,0,0]
    if mute:
        # Ideal clamp sets nodeA=0: z=-y. y retains its capacitor voltage.
        a=[row[1:] for row in a[1:]];a[0]=[-(1/r2+1/r3)/c2,0,0,0];b=[0]*4
    return a,b

def transition(rate,mute=False,load=LOAD_OHMS):
    a,b=continuous(mute,load);n=len(a)
    extended=[[(a[i][j] if j<n else b[i])/rate for j in range(n+1)] for i in range(n)]+[[0]*(n+1)]
    matrix=expm(extended)
    if not mute:return [row[:6] for row in matrix[:5]]
    rows=[[0]+row[:4]+[0] for row in matrix[:4]]
    return [[-x for x in rows[0]]]+rows

def quantized(rate,mute=False):return [[round(x*(1<<COEFFICIENT_BITS)) for x in row] for row in transition(rate,mute)]

class Model:
    def __init__(self,rate,integer=False):
        self.integer=integer;self.matrix=[quantized(rate,m) if integer else transition(rate,m) for m in (False,True)];self.state=[0]*5
    def tick(self,code,mute):
        u=code*DAC_SCALE if self.integer else code*(5/2700)*1500/256
        result=[sum(a*b for a,b in zip(row,self.state+[u])) for row in self.matrix[int(mute)]]
        if self.integer:
            def rounding(v):
                q=(abs(v)+(1<<(COEFFICIENT_BITS-1)))>>COEFFICIENT_BITS
                return max(-(1<<31),min((1<<31)-1,-q if v<0 else q))
            result=list(map(rounding,result))
        self.state=result;return result

def coupling(frequency,load=LOAD_OHMS):
    s=2j*math.pi*frequency;r,cc,cs=10000,10e-6,1000e-12
    return s*cc*load/(1+s*(load*cs+cc*(r+load))+s*s*cc*r*load*cs)

def emit_coefficients():
    lines=['// SPDX-License-Identifier: GPL-3.0-or-later','// Generated from tools/dac_switched_model.py; Q30, 5 rows x 6 terms per mode.']
    lines+=['function automatic signed [31:0] coefficient(input bit muted,input [4:0] index);']
    for rate in (192000,384000):
        lines+=['    '+('if' if rate==192000 else 'else if')+f' (SAMPLE_HZ=={rate}) begin','        case ({muted,index})']
        for mute in (False,True):
            for index,value in enumerate(x for row in quantized(rate,mute) for x in row):
                if not -(1<<31)<=value<(1<<31):raise RuntimeError('Q30 coefficient range')
                literal=("-32'sd"+str(-value)) if value<0 else ("32'sd"+str(value))
                lines.append(f"            6'd{int(mute)*32+index}: coefficient={literal};")
        lines+=['            default: coefficient=0;','        endcase','    end']
    lines+=['    else coefficient=0;','endfunction','']
    return '\n'.join(lines)

if __name__=='__main__':
    from pathlib import Path
    root=Path(__file__).resolve().parents[1]
    (root/'rtl/analog/sb_dac_switched_coeffs.svh').write_text(emit_coefficients(),encoding='utf-8')
    print('DAC_SCALE',DAC_SCALE)
