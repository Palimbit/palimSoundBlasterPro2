#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Shared loaded volume/coupling: 3 capacitor states, linear input interpolation."""
from functools import lru_cache
import sys
from qualify_card import ROOT,require
from dac_volume_model import continuous,passive
from dac_switched_model import expm
sys.path.insert(0,str(ROOT/'work/plot-deps'))
import numpy as np
FAST_HZ=1536000
BITS=36

def system(setting):
    a,b,c=continuous(False,setting);a=np.array(a);return a[3:,3:],a[3:,2],np.array(c[3:])

@lru_cache(None)
def matrix(clock,cycles,setting):
    a,b,c=system(setting);dt=cycles/clock;extended=np.zeros((5,5));extended[:3,:3]=a*dt;extended[:3,3]=b*dt;extended[3,4]=1
    e=np.array(expm(extended.tolist()));m=np.column_stack((e[:3,:3],e[:3,3]-e[:3,4],e[:3,4]))
    return np.vstack((m,c@m))

@lru_cache(None)
def coefficients(clock,cycles,setting):return [[round(float(v)*(1<<BITS)) for v in row] for row in matrix(clock,cycles,setting)]

def limit(v,bits=40):return max(-(1<<(bits-1)),min((1<<(bits-1))-1,v))
def rounding(v,bits=36):return (-1 if v<0 else 1)*((abs(v)+(1<<(bits-1)))>>bits)

class Model:
    def __init__(self,clock,integer=False):self.clock=clock;self.integer=integer;self.state=[0]*3;self.previous=0
    def tick(self,value,cycles,setting):
        u=value*256 if self.integer else value
        m=coefficients(self.clock,cycles,setting) if self.integer else matrix(self.clock,cycles,setting)
        values=[sum(c*x for c,x in zip(row,self.state+[self.previous,u])) for row in m]
        if self.integer:
            values=[rounding(v) for v in values];require(all(-(1<<39)<=v<(1<<39) for v in values),'output state range');values=[limit(v) for v in values]
        self.state=values[:3];self.previous=u
        return limit(rounding(values[3],8),32) if self.integer else float(values[3])

def crosscheck():
    worst=0.;mag=0.;phase=0.
    for setting in range(4):
        a,b,c=system(setting);lam,v=np.linalg.eig(a);vi=np.linalg.inv(v);drive=vi@b
        for clock in (50000000,28125000):
            for n in (clock//FAST_HZ,clock//FAST_HZ+1):
                dt=n/clock;x=lam*dt;phi2=np.where(abs(x)<.001,.5+x/6+x*x/24+x*x*x/120+x**4/720,(np.expm1(x)-x)/(x*x))
                e=v@np.diag(np.exp(x))@vi;g=v@(drive*np.expm1(x)/lam);gd=v@(drive*dt*phi2)
                independent=np.column_stack((e,g-gd,gd));independent=np.vstack((independent,c@independent))
                worst=max(worst,float(np.max(np.abs(matrix(clock,n,setting)-independent))))
        if setting:
            m=matrix(FAST_HZ,1,setting)
            for f in np.geomspace(20,18000,301):
                z=np.exp(-2j*np.pi*f/FAST_HZ);response=c@np.linalg.solve(np.eye(3)-m[:3,:3]*z,m[:3,3]*z+m[:3,4]);ideal=passive(float(f),setting)
                ratio=response/ideal;mag=max(mag,abs(20*np.log10(abs(ratio))));phase=max(phase,abs(float(np.angle(ratio))*180/np.pi))
    require(worst<1e-11 and mag<.01 and phase<.01,'independent output matrix and nominal-grid interpolation response')
    return dict(modal_matrix_max_error=worst,interpolation_max_magnitude_error_db_20_18000=float(mag),interpolation_max_phase_error_degrees_20_18000=phase,
        scope='ideal loaded network, nominal uniform 1.536 MHz linear interpolation; not whole-card accuracy or measured voltage calibration')

def emit():
    s=['// SPDX-License-Identifier: GPL-3.0-or-later','// Generated Q36 transition and endpoint output; linearly interpolated mix input.',
       'function automatic signed [39:0] coefficient(input [1:0] setting,input long_period,input [1:0] row,input [2:0] column);']
    for clock in (50000000,28125000):
        s+=['    '+('if' if clock==50000000 else 'else if')+f' (CLOCK_HZ=={clock}) begin','        case ({setting,long_period,row,column})']
        for setting in range(4):
            for long_period in (0,1):
                m=coefficients(clock,clock//FAST_HZ+long_period,setting)
                for r in range(4):
                    for col in range(5):
                        q=m[r][col];require(-(1<<39)<=q<(1<<39),'output coefficient range')
                        s.append(f"            8'd{setting*64+long_period*32+r*8+col}: coefficient="+(f"-40'sd{-q};" if q<0 else f"40'sd{q};"))
        s+=['            default: coefficient=0;','        endcase','    end']
    return '\n'.join(s+['    else coefficient=0;','endfunction',''])

if __name__=='__main__':
    (ROOT/'rtl/analog/sb_audio_output_coeffs.svh').write_text(emit(),encoding='utf-8');print(crosscheck())
