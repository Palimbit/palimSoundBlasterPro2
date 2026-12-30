#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Authored ideal DAC/U5A/U11 DSP-path equations and numerical models."""
import math

COEFFICIENT_BITS=28
VOLT_BITS=20
DAC_SCALE=round((5/2700)*1500/256*(1<<VOLT_BITS))

def coefficients(rate):
    # Verified R10/R11/R12/C51/C35 topology; ideal voltage follower.
    r1,r2,r3,c1,c2=39000,68000,470000,2200e-12,330e-12
    d0=1+(r1+r2)/r3;d1=(r1+r2)*c2+r1*r2*c1/r3;d2=r1*r2*c1*c2
    k=2*rate;normal=d0+d1*k+d2*k*k
    lowpass=[1/normal,2/normal,1/normal,2*(d0-d2*k*k)/normal,(d0-d1*k+d2*k*k)/normal]
    # U11 DSP input: 27k; feedback: 10k || 1000p; inversion included.
    normal=1+k*10000*1000e-12;g=-10000/27000
    mixer=[g/normal,g/normal,0,(1-k*10000*1000e-12)/normal,0]
    return lowpass,mixer

def quantized(rate):return [[round(x*(1<<COEFFICIENT_BITS)) for x in stage] for stage in coefficients(rate)]

def analog(frequency):
    s=2j*math.pi*frequency;r1,r2,r3,c1,c2=39000,68000,470000,2200e-12,330e-12
    lp=1/(1+(r1+r2)/r3+s*((r1+r2)*c2+r1*r2*c1/r3)+s*s*r1*r2*c1*c2)
    mix=(-10000/27000)/(1+s*10000*1000e-12)
    return lp,mix

def discrete(stage,frequency,rate):
    b0,b1,b2,a1,a2=stage;z=complex(math.cos(-2*math.pi*frequency/rate),math.sin(-2*math.pi*frequency/rate))
    return (b0+b1*z+b2*z*z)/(1+a1*z+a2*z*z)

class Filter:
    def __init__(self,stage,integer=False):self.c=stage;self.state=[0,0,0,0];self.integer=integer
    def tick(self,x):
        b0,b1,b2,a1,a2=self.c;x1,x2,y1,y2=self.state
        value=b0*x+b1*x1+b2*x2-a1*y1-a2*y2
        if self.integer:
            magnitude=(abs(value)+(1<<(COEFFICIENT_BITS-1)))>>COEFFICIENT_BITS
            value=-magnitude if value<0 else magnitude
            value=max(-(1<<23),min((1<<23)-1,value))
        self.state=[x,x1,value,y1];return value

def sine_fit(samples,frequency,rate):
    # Least squares DC + sine + cosine; supports non-integral periods.
    matrix=[[0.0]*4 for _ in range(3)]
    for index,value in enumerate(samples):
        t=2*math.pi*frequency*index/rate;basis=[1,math.sin(t),math.cos(t)]
        for i in range(3):
            for j in range(3):matrix[i][j]+=basis[i]*basis[j]
            matrix[i][3]+=basis[i]*value
    for i in range(3):
        pivot=max(range(i,3),key=lambda j:abs(matrix[j][i]));matrix[i],matrix[pivot]=matrix[pivot],matrix[i]
        scale=matrix[i][i]
        for j in range(i,4):matrix[i][j]/=scale
        for k in range(3):
            if k==i:continue
            scale=matrix[k][i]
            for j in range(i,4):matrix[k][j]-=scale*matrix[i][j]
    return math.hypot(matrix[1][3],matrix[2][3])
