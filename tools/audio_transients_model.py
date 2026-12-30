#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent continuous stereo cascade with ideal mute and sampled controls."""
from functools import lru_cache
import math
from audio_output_model import np,system as output_system
from dsp_event_model import system as dsp_system
from opl_prefilter_model import system as opl_system
from cms_prefilter_model import system as cms_system
from dac_switched_model import expm as scalar_expm
from mixer_model import transfer
from dac_linear_model import analog
from dac_volume_model import passive
from qualify_card import require

@lru_cache(None)
def system(mute,setting):
    a=np.zeros((17,17));b=np.zeros((17,4));c=np.zeros((2,17))
    if mute:
        ad,bd=dsp_system(True);a[1:3,1:3]=ad;a[0]=-a[1]
    else:
        ad,bd=dsp_system(False);a[:3,:3]=ad;b[:3,0]=bd
    ao,bo=opl_system();a[3:5,3:5]=ao;b[3:5,1]=bo
    ac,bc=cms_system()
    for side,base in enumerate((5,8)):
        a[base:base+3,base:base+3]=ac;b[base:base+3,2+side]=bc
    av,bv,cv=output_system(setting)
    for side,base in enumerate((11,14)):
        a[base:base+3,base:base+3]=av
        for mix in (2,4,7+3*side):a[base:base+3,mix]=bv
        c[side,base:base+3]=cv
    return a,b,c

def exponential(m):
    # NumPy arithmetic, separate from scalar-list transition implementation.
    norm=float(np.max(np.sum(abs(m),axis=1)));s=max(0,math.ceil(math.log2(norm/.5))) if norm else 0
    x=m/(2**s);total=term=np.eye(len(x))
    for k in range(1,100):
        term=term@x/k;total=total+term
        if float(np.max(abs(term)))<1e-18:break
    else:raise RuntimeError('continuous exponential convergence')
    for _ in range(s):total=total@total
    return total

@lru_cache(None)
def transition(clock,n,mute,setting):
    a,b,c=system(mute,setting);extended=np.zeros((21,21));extended[:17,:17]=a;extended[:17,17:]=b
    return exponential(extended*(n/clock))[:17]

def crosscheck():
    impedance=modal=0.
    for setting in range(4):
        for mute in (False,True):
            a,b,c=system(mute,setting)
            require(max(np.linalg.eigvals(a).real)<1e-8,'stable continuous cascade, constrained zero mute coordinate allowed')
            for hz in np.geomspace(20,18000,31):
                h=c@np.linalg.solve(2j*np.pi*hz*np.eye(17)-a,b)
                d=np.prod(analog(hz))*passive(hz,setting) if not mute else 0j
                o=transfer(hz)[1]*passive(hz,setting);cms=transfer(hz)[2]*passive(hz,setting)
                ideal=np.array([[d,o,cms,0],[d,o,0,cms]])
                impedance=max(impedance,float(np.max(abs(h-ideal))))
            # Independent scalar-list exponential on one short interval per state topology.
            ext=np.zeros((21,21));ext[:17,:17]=a;ext[:17,17:]=b
            other=np.array(scalar_expm((ext*33/50000000).tolist()))[:17]
            modal=max(modal,float(np.max(abs(other-transition(50000000,33,mute,setting)))))
    require(impedance<1e-12 and modal<1e-12,'continuous cascade crosschecks')
    return dict(max_impedance_error=impedance,max_independent_transition_error=modal,states=17,ideal_mute=True,
        volume_rule='setting latched for a fine job applies over that represented interval; capacitor coordinates retained')

class Reference:
    def __init__(self,events,clock):
        self.events=events;self.clock=clock;self.state=np.zeros(17);self.now=0;self.index=0
        require(events[0]['cycle']==1,'initial continuous source interval')
    def tick(self,end,setting):
        while self.now<end:
            e=self.events[self.index];edge=self.events[self.index+1]['cycle']-1 if self.index+1<len(self.events) else end+1
            stop=min(end,edge);n=stop-self.now
            if n:
                if e['mute']:self.state[0]=-self.state[1]
                u=np.array([e['code']*(5/2700)*1500/256,e['opl']/(1<<28),e['cms_l']/(1<<28),e['cms_r']/(1<<28)])
                m=transition(self.clock,n,bool(e['mute']),setting);self.state=m[:,:17]@self.state+m[:,17:]@u;self.now=stop
            if self.now==edge and self.index+1<len(self.events):self.index+=1
        # Endpoint output uses the captured setting, including direct wiper response.
        return system(bool(self.events[self.index]['mute']),setting)[2]@self.state
