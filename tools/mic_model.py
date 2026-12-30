#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Circuit-derived microphone reference. Semiconductor parameters are assumptions.

Linear states: C30(p-u), C31(a-b), C32(b), incremental C38(t), C41(y).
The nonlinear reference adds pump C40 and envelope C39 with an Ebers-Moll
shunt transistor and constant-drop diodes. It is not a measured AGC model.
"""
from functools import lru_cache
import math
from audio_output_model import np,rounding
from dac_switched_model import expm
from qualify_card import require
BIAS=5*39000/139000
BIAS_Q36=round(BIAS*(1<<36))
DAC_STEP_Q36=2912711*256

def system(shunt=0.):
    a=np.zeros((5,5));b=np.zeros(5)
    a[0,:3]=[-1,1,1];a[0]*=1/(68000*10e-6);b[0]=-1/(68000*10e-6)
    a[1,:3]=[1/68000,-2/68000,-1/68000];a[1]/=1000e-12;b[1]=1/(68000*1000e-12)
    a[2,1]=1/(68000*330e-12);a[2,2]=-1/(470000*330e-12)
    a[3,2]=1/(10000*10e-6);a[3,3]=-(1/10000+shunt)/10e-6
    a[4,2]=-1/(10000*47e-12);a[4,3]=(1/10000+shunt)/47e-12;a[4,4]=-1/(470000*47e-12)
    return a,b

@lru_cache(None)
def matrix(clock,n):
    a,b=system();m=np.zeros((6,6));m[:5,:5]=a;m[:5,5]=b
    return np.array(expm((m*n/clock).tolist()))[:5]

@lru_cache(None)
def coefficients(clock,n):return [[round(float(v)*(1<<36)) for v in r] for r in matrix(clock,n)]

class Linear:
    def __init__(self,clock,integer=False):self.clock=clock;self.integer=integer;self.state=[0]*5
    def tick(self,u,n):
        m=coefficients(self.clock,n) if self.integer else matrix(self.clock,n);x=self.state+[u*256 if self.integer else u]
        v=[sum(c*y for c,y in zip(r,x)) for r in m]
        if self.integer:
            v=[rounding(y) for y in v];require(all(-(1<<39)<=y<(1<<39) for y in v),'linear microphone state range')
        self.state=v;return v[-1]

def adc(q36):return max(0,min(255,(q36+BIAS_Q36)//DAC_STEP_Q36))

def impedance(hz,shunt=0.):
    s=2j*np.pi*hz;g7=g6=1/68000;g5=1/470000
    m=np.array([[s*10e-6+g7,-g7,0],[-g7,g7+g6+s*1000e-12,-g6-s*1000e-12],[0,-g6,g6+g5+s*330e-12]],dtype=complex)
    pre=np.linalg.solve(m,[s*10e-6,0,0])[-1]
    gain=-(470000/(1+s*470000*47e-12))*(s*10e-6)/(1+10000*(shunt+s*10e-6))
    return pre*gain

def junctions(t,vb,isat,bf,br,vt):
    eb=math.exp(max(-80,min(40,vb/vt)));ec=math.exp(max(-80,min(40,(vb-t)/vt)));ar=br/(br+1)
    ic=isat*((eb-1)-(ec-1)/ar);ib=isat*((eb-1)/bf+(ec-1)/br)
    return ic,ib,isat*ec/(ar*vt),isat*(eb-ec/ar)/vt,-isat*ec/(br*vt),isat*(eb/bf+ec/br)/vt

class Agc:
    """Implicit circuit integration, theta=1 BE or 0.5 trapezoidal.

    Ideal op amps, precharged DC operating point, no rail/slew/bias model.
    Constant diode drops and uncalibrated transistor parameters are explicit.
    """
    def __init__(self,rate,*,theta=.5,vd=.6,isat=1e-14,bf=100.,br=1.,vt=.02585):
        self.rate=rate;self.dt=1/rate;self.theta=theta;self.vd=vd;self.isat=isat;self.bf=bf;self.br=br;self.vt=vt
        self.pre=Linear(rate);self.x=np.array([0.,0.,BIAS,0.,0.]);self.previous_b=0.;self.maximum_iterations=0
        self.mass=np.zeros((5,5));self.mass[0,0]=10e-6;self.mass[1,0]=10e-6;self.mass[1,1]=47e-12;self.mass[2,2]=100e-6;self.mass[3,3]=10e-6
        self.scale=np.array([10000.,470000.,self.dt/100e-6,self.dt/10e-6,33000.])
    def flow(self,x,b):
        t,y,w,e,vb=x;p=BIAS+y-w;d1=1/470 if p< -self.vd else 0.;d2=1/470 if p>e+self.vd else 0.
        i1=min(0.,(p+self.vd)/470);i2=max(0.,(p-e-self.vd)/470)
        ic,ib,it,iv,bt,bv=junctions(t,vb,self.isat,self.bf,self.br,self.vt)
        f=np.array([(t-b)/10000+ic,y/470000,-i1-i2,-i2+ib,(e-vb)/33000-ib])
        j=np.zeros((5,5));j[0,0]=1/10000+it;j[0,4]=iv;j[1,1]=1/470000
        j[2,1]=-d1-d2;j[2,2]=d1+d2;j[2,3]=d2
        j[3,0]=bt;j[3,1]=-d2;j[3,2]=d2;j[3,3]=d2;j[3,4]=bv
        j[4,0]=-bt;j[4,3]=1/33000;j[4,4]=-1/33000-bv
        return f,j
    def tick(self,u):
        self.pre.tick(u,1);b=self.pre.state[2];old=self.x.copy();fo,_=self.flow(old,self.previous_b);x=old.copy();weight=np.array([self.theta]*4+[1.])
        for it in range(40):
            f,j=self.flow(x,b);res=self.mass@(x-old)/self.dt+weight*f+np.array([1-self.theta]*4+[0.])*fo
            if float(np.max(abs(res*self.scale)))<1e-9:break
            jac=self.mass/self.dt+weight[:,None]*j;delta=np.linalg.solve(jac*self.scale[:,None],-res*self.scale)
            fraction=min(1.,.05/max(abs(delta[0]),abs(delta[4]),1e-30));x+=fraction*delta
        else:raise RuntimeError('AGC circuit Newton convergence')
        self.maximum_iterations=max(self.maximum_iterations,it+1);self.x=x;self.previous_b=b
        return BIAS+x[1]

def emit():
    s=['// SPDX-License-Identifier: GPL-3.0-or-later','// Generated Q36 ideal linear microphone path, T2 off.',
       'function automatic signed [39:0] coefficient(input long_period,input [2:0] row,input [2:0] col);']
    for clock in (50000000,28125000):
        s+=['    '+('if' if clock==50000000 else 'else if')+f' (CLOCK_HZ=={clock}) begin','        case ({long_period,row,col})']
        for long in (0,1):
            for row,r in enumerate(coefficients(clock,clock//1536000+long)):
                for col,q in enumerate(r):
                    require(-(1<<39)<=q<(1<<39),'microphone coefficient range')
                    s.append(f"            7'd{long*64+row*8+col}: coefficient="+(f"-40'sd{-q};" if q<0 else f"40'sd{q};"))
        s+=['            default: coefficient=0;','        endcase','    end']
    return '\n'.join(s+['    else coefficient=0;','endfunction',''])

if __name__=='__main__':
    import json
    from mic_reference import verify
    print(json.dumps(verify(),indent=2));print('BIAS',BIAS,'ADC bias',adc(0));print('gains',[abs(impedance(f)) for f in (20,100,1000,4000,8000,18000)])
    print('coeff maxima',max(abs(v) for c in (50000000,28125000) for n in (c//1536000,c//1536000+1) for r in matrix(c,n) for v in r))
