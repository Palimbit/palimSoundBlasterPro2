#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Linear spectral experiment; normalization is not physical CMS calibration."""
import sys,math
from qualify_card import ROOT,require
sys.path.insert(0,str(ROOT/'work/plot-deps'))
import numpy as np
from mixer_model import continuous,transition,transfer

CMS_HZ=7159090

def tone_hz(octave,register):return CMS_HZ/(2*((511-register)<<(8-octave)))

def components(rate):
    a,b=map(np.array,continuous());ids=[1,2,5];small=a[np.ix_(ids,ids)];drive=b[ids,2]
    poles,vectors=np.linalg.eig(small);residues=vectors[-1,:]*np.linalg.solve(vectors,drive)
    discrete=np.exp(poles/rate);weights=residues*np.expm1(poles/rate)/poles
    return poles,residues,discrete,weights

def responses(frequency,rate):
    f=np.asarray(frequency,dtype=float);p,r,d,w=components(rate)
    analog=np.sum(r/(2j*np.pi*f[...,None]-p),axis=-1)
    z=np.exp(2j*np.pi*f/rate)
    digital=np.sum(w/(1-d/z[...,None]),axis=-1)
    aperture=np.sinc(f/rate)*np.exp(-1j*np.pi*f/rate)
    return analog,digital,aperture

def crosscheck():
    worst_analog=worst_discrete=0.0
    for rate in (192000,384000):
        frequencies=np.geomspace(1,1e7,181);analog,digital,_=responses(frequencies,rate)
        independent=np.array([transfer(f)[2] for f in frequencies])
        worst_analog=max(worst_analog,float(np.max(np.abs(analog-independent))))
        matrix=np.array(transition(rate));e=matrix[:,:7];g=matrix[:,9]
        full=np.array([(np.linalg.solve(np.eye(7)-e/np.exp(2j*np.pi*f/rate),g))[5] for f in frequencies])
        worst_discrete=max(worst_discrete,float(np.max(np.abs(digital-full))))
    require(worst_analog<1e-12 and worst_discrete<1e-12,'independent analog impedance and full-state ZOH crosscheck')
    return dict(analog_absolute_error=worst_analog,discrete_absolute_error=worst_discrete)

def sweep():
    rows=[];summaries={};harmonics=np.arange(1,4096,2);dc=abs(transfer(0)[2])
    for rate in (192000,384000):
        worst_by_cap={cap:None for cap in (1023,2047,4095)};pre_worst=None
        for octave in range(8):
            for register in range(256):
                fundamental=tone_hz(octave,register);source=harmonics*fundamental
                folded=(source+rate/2)%rate-rate/2
                mask=(source>rate/2)&(np.abs(folded)>=20)&(np.abs(folded)<=18000)
                f=source[mask];alias=folded[mask];hs=harmonics[mask]
                if not len(f):continue
                analog,digital,aperture=responses(f,rate);amplitudes=2/(np.pi*hs)
                candidate=amplitudes*np.abs(aperture*digital)/dc
                # The reference analog signal is filtered before sampling.
                reference=amplitudes*np.abs(analog)/dc
                error=amplitudes*np.abs(aperture*digital-analog)/dc
                for cap in worst_by_cap:
                    allowed=np.flatnonzero(hs<=cap)
                    if not len(allowed):continue
                    i=allowed[np.argmax(error[allowed])]
                    row=dict(rate=rate,octave=octave,register=register,fundamental_hz=fundamental,harmonic=int(hs[i]),
                        source_hz=float(f[i]),signed_alias_hz=float(alias[i]),candidate_db=float(20*np.log10(candidate[i])),
                        reference_db=float(20*np.log10(reference[i])),error_db=float(20*np.log10(error[i])))
                    if worst_by_cap[cap] is None or row['error_db']>worst_by_cap[cap]['error_db']:worst_by_cap[cap]=row
                    if cap==4095:rows.append(row)
                i=int(np.argmax(reference));pre=dict(rate=rate,octave=octave,register=register,harmonic=int(hs[i]),
                    source_hz=float(f[i]),signed_alias_hz=float(alias[i]),reference_db=float(20*np.log10(reference[i])))
                if pre_worst is None or pre['reference_db']>pre_worst['reference_db']:pre_worst=pre
        require(all(worst_by_cap[c]==worst_by_cap[4095] for c in (1023,2047)),'same worst line across three harmonic limits')
        require(worst_by_cap[4095]['error_db']> -80,'counterexample rejects 80dB target')
        summaries[str(rate)]=dict(worst_error=worst_by_cap[4095],worst_reference_alias=pre_worst,
            harmonic_limits=[1023,2047,4095],worst_line_converged=True,
            note='largest line in the finite sweep, not an infinite-spectrum bound or silicon measurement')
    return rows,summaries

def fit_harmonics(values,rate,clock):
    values=np.asarray(values,dtype=float);index=np.arange(512,len(values));values=values[512:]
    t=((index+1)*clock+rate-1)//rate/clock
    hs=np.arange(1,128,2);frequencies=hs*tone_hz(7,255);folded=(frequencies+rate/2)%rate-rate/2
    angles=2*np.pi*t[:,None]*folded
    design=np.column_stack((np.ones(len(index)),np.sin(angles),np.cos(angles)))
    fit,_,_,_=np.linalg.lstsq(design,values,rcond=None);amplitudes=np.hypot(fit[1:65],fit[65:])
    h=25 if rate==192000 else 53;i=int(np.flatnonzero(hs==h)[0]);dc=abs(transfer(0)[2])
    _,digital,aperture=responses(np.array([h*tone_hz(7,255)]),rate)
    expected=2/(np.pi*h)*abs(digital[0]*aperture[0])/dc
    measured=amplitudes[i]/dc
    db=20*math.log10(measured);expected_db=20*math.log10(expected)
    require(abs(db-expected_db)<1.5,'native RTL alias agrees with spectral prediction within 1.5dB')
    require(db> -80,'native RTL alias exceeds engineering limit')
    return dict(harmonic=h,alias_hz=float(abs(folded[i])),measured_candidate_db=db,predicted_candidate_db=expected_db,
        prediction_difference_db=db-expected_db,fit_harmonics=64,discarded_startup_windows=512,
        reference='1-unit source span times magnitude of analog DC gain',
        limitation='isolated known tone; not a hardware capture or a complete-card noise floor')
