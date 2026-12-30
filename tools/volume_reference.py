#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""PCB/value evidence, independent eigensystem and impedance-divider checks."""
import csv,re,sys
from pathlib import Path
from qualify_card import ROOT,sha,require
from switched_reference import verify_reference as prior_verify,pcb_pins
from dac_volume_model import continuous,transition,passive,FRACTIONS,POT_OHMS,INPUT_OHMS
from dac_linear_model import analog

def verify_reference():
    prior=prior_verify();pins=pcb_pins()
    groups=[['S2.2A','C1.2'],['C1.1','U4.10'],['S2.2B','C14.2'],['C14.1','U4.7'],['S2.3','U4.4','U4.5','U4.9','U4.12','U4.13']]
    for group in groups:require(len({pins[key] for key in group})==1,'volume PCB net '+str(group))
    require(len({pins[group[0]] for group in groups})==len(groups),'distinct volume nets')
    text=(ROOT/'reference/snark-barker/SnarkBarker.sch').read_text(encoding='utf-8');parts={};s2=None
    for block in text.split('$Comp\n')[1:]:
        ref=re.search(r'^F 0 "([^"]+)"',block,re.M);value=re.search(r'^F 1 "([^"]+)"',block,re.M)
        if ref and value:parts[ref[1]]=value[1]
        if ref and ref[1]=='S2':s2=block
    expected={'C1':'10uF 16V','C14':'10uF 16V','S2':'ALPS_RK08H_DUAL','U4':'TEA2025B'}
    with (ROOT/'reference/snark-barker/SnarkBarker.csv').open(encoding='utf-8',newline='') as stream:
        bom={ref:row['Value'] for row in csv.DictReader(stream) for ref in row['Reference(s)'].split(', ')}
    for ref,value in expected.items():require(parts[ref]==value and bom[ref]==value,'volume component '+ref)
    require('688-RK08H12100F3' in s2,'S2 exact purchase reference')
    sys.path.insert(0,str(ROOT/'work/plot-deps'));import numpy as np
    spectral=nodal=0.0;poles={}
    for setting in range(4):
        for mute in (False,True):
            a,b,_=continuous(mute,setting);a=np.array(a);b=np.array(b);n=len(b)
            values,vectors=np.linalg.eig(a);require(np.max(values.real)<0,'stable continuous circuit')
            poles[f'{setting}-{int(mute)}']=sorted(float(v.real) for v in values)
            for rate in (192000,384000):
                e=vectors@np.diag(np.exp(values/rate))@np.linalg.inv(vectors);bd=np.linalg.solve(a,(e-np.eye(n))@b)
                table=np.array(transition(rate,mute,setting));sub=table[1:6,1:6] if mute else table[:6,:6]
                spectral=max(spectral,float(np.max(np.abs(e-sub))))
                spectral=max(spectral,float(np.max(np.abs(bd-(table[1:6,6] if mute else table[:6,6])))))
                require(np.max(np.abs(e.imag))<1e-12,'real spectral reconstruction')
        a,b,out=continuous(False,setting);a=np.array(a);b=np.array(b)
        for hz in (.1,1,10,100,1000,4000,8000,18000):
            solution=np.linalg.solve(2j*np.pi*hz*np.eye(6)-a,b);lp,mix=analog(hz)
            nodal=max(nodal,abs(np.array(out)@solution-lp*mix*passive(hz,setting)))
    require(spectral<1e-10,'independent eigensystem exponential agrees')
    require(nodal<1e-10,'separate complex impedances agree')
    return dict(result='pass',prior=prior,pcb_groups=len(groups),components=expected,part='RK08H12100F3',
        pot_ohms=POT_OHMS,pot_status='nominal catalogue interpretation; no measured part or angular calibration',
        input_ohms=INPUT_OHMS,input_status='typical small-signal impedance at 9V/25C; not a guaranteed linear resistor',
        fractions=list(FRACTIONS),spectral_max_error=spectral,nodal_max_error=nodal,poles=poles,numpy_version=np.__version__,source_sha256=sha(Path(__file__)))

if __name__=='__main__':
    import json
    print(json.dumps(verify_reference(),indent=2))
