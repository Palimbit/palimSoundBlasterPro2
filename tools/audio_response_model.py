#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Whole authored audio path: nominal-grid transfer and independent impedances.

No source engine, firmware or physical source-voltage calibration is implied.
The DSP input is the ideal held DAC voltage, before its low-pass network.
"""
from functools import lru_cache
from audio_output_model import np, matrix as output_matrix, system as output_system
from cms_prefilter_model import matrix as cms_matrix, system as cms_system
from opl_prefilter_model import matrix as opl_matrix, system as opl_system
from dac_linear_model import analog
from dac_volume_model import passive
from mixer_model import transfer
from audio_decimator_model import quantized

FAST=1536000
SOURCES=('dsp','opl','cms')

@lru_cache(None)
def fir_coefficients(grid,pcm):
    q=np.array(quantized(grid//pcm),dtype=float)/(1<<30)
    return q,np.arange(len(q))-(len(q)-1)/2

def fir(f,grid,pcm):
    q,n=fir_coefficients(grid,pcm)
    return float(q@np.cos(2*np.pi*f*n/grid))

def continuous_branch(source,f):
    return np.prod(analog(f)) if source=='dsp' else transfer(f)[SOURCES.index(source)]

def response(source,f,setting,grid,pcm,*,digital=True):
    """FIR group delay removed; output high-pass and loading retained."""
    branch=continuous_branch(source,f)
    common=passive(f,setting)
    if digital:
        z=np.exp(-2j*np.pi*f/FAST)
        if source!='dsp':
            system,transition=(opl_system,opl_matrix) if source=='opl' else (cms_system,cms_matrix)
            a,b=system();n=len(b);m=transition(FAST,1)
            # Exact average of a continuous sine over the preceding fast interval.
            aperture=np.sinc(f/FAST)*np.exp(-1j*np.pi*f/FAST)
            branch=np.linalg.solve(np.eye(n)-m[:,:n]*z,m[:,n])[-1]*aperture
        a,b,c=output_system(setting);m=output_matrix(FAST,1,setting)
        common=c@np.linalg.solve(np.eye(3)-m[:3,:3]*z,m[:3,3]*z+m[:3,4])
    return complex(branch*common*fir(f,grid,pcm))

def continuous_system(source,setting):
    """Cascade state matrices, independently checked against impedance response."""
    if source=='dsp':
        from dac_switched_model import continuous
        a,b=map(np.array,continuous(False));a=a[:3,:3];b=b[:3]
    else:
        a,b=(opl_system if source=='opl' else cms_system)()
    ao,bo,co=output_system(setting);n=len(b);all_a=np.zeros((n+3,n+3))
    all_a[:n,:n]=a;all_a[n:,n:]=ao;all_a[n:,n-1]=bo
    return all_a,np.concatenate((b,np.zeros(3))),np.concatenate((np.zeros(n),co))

def characterize():
    points=np.geomspace(20,18000,401);curves=[];worst_mag=worst_phase=worst_impedance=0.
    for source in SOURCES:
        for setting in (1,2,3):
            a,b,c=continuous_system(source,setting)
            for f in points[::10]:
                direct=c@np.linalg.solve(2j*np.pi*f*np.eye(len(b))-a,b)
                worst_impedance=max(worst_impedance,abs(direct-continuous_branch(source,float(f))*passive(float(f),setting)))
            for grid in (192000,384000):
                for pcm in (48000,96000):
                    for f in points:
                        candidate=response(source,float(f),setting,grid,pcm)
                        reference=response(source,float(f),setting,grid,pcm,digital=False)
                        ratio=candidate/reference;db=float(20*np.log10(abs(ratio)));phase=float(np.angle(ratio,deg=True))
                        worst_mag=max(worst_mag,abs(db));worst_phase=max(worst_phase,abs(phase))
                        curves.append(dict(source=source,setting=setting,grid_hz=grid,pcm_hz=pcm,hz=float(f),
                            gain_db=float(20*np.log10(abs(candidate))),continuous_with_same_fir_db=float(20*np.log10(abs(reference))),
                            error_db=db,phase_error_degrees=phase))
    # The event reference uses modal propagation; compare its augmented held-input
    # transition against a separate scaling/squaring Taylor exponential.
    from dac_switched_model import expm
    a,b,c=continuous_system('cms',3);p,v=np.linalg.eig(a);vi=np.linalg.inv(v);drive=vi@b;worst_modal=0.
    for clock in (50000000,28125000):
        for n in (1,18,19,32,33,2000):
            extended=np.zeros((7,7));extended[:6,:6]=a;extended[:6,6]=b
            reference=np.array(expm((extended*n/clock).tolist()))[:6]
            modal=np.column_stack((v@np.diag(np.exp(p*n/clock))@vi,v@(drive*np.expm1(p*n/clock)/p)))
            worst_modal=max(worst_modal,float(np.max(abs(reference-modal))))
    return curves,dict(points_per_curve=len(points),curves=36,total_points=len(curves),
        max_magnitude_error_db=worst_mag,max_phase_error_degrees=worst_phase,impedance_state_max_complex_error=worst_impedance,
        continuous_modal_transition_max_error=worst_modal,
        frequency_range_hz=[20,18000],fine_grid_hz=FAST,fir_delay_pcm_samples=24,
        scope='Floating nominal uniform grid, static volume fractions 1/4, 1/2, 1; independent continuous impedances plus the same export FIR. Not a bound on rational-clock RTL or physical accuracy.')
