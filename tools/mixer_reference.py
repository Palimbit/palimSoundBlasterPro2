#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Selected board facts and independent numeric validation for the mixer."""
import csv,re,sys
from pathlib import Path
from qualify_card import ROOT,sha,require
from dac_topology import verify
from switched_reference import pcb_pins
from mixer_model import continuous,transition,transfer

def verify_reference():
    prior=verify();pins=pcb_pins()
    groups=[['U5.1','R22.2','R25.2'],['U11.14','U11.13','R35.2'],['R35.1','C57.1','R28.2','R31.2'],
        ['U14.4','U15.4','R32.1','R36.2','C63.1'],['U14.5','U15.5','R33.1','R37.2','C78.1'],
        ['R36.1','R29.2','C58.1'],['R37.1','R30.2','C60.1'],['U11.9','R25.1','R28.1','R29.1','R24.2','C54.1'],
        ['U11.6','R22.1','R31.1','R30.1','R23.2','C49.2'],['U11.8','R24.1','C54.2'],['U11.7','R23.1','C49.1'],
        ['R32.2','R33.2','R38.2'],['C57.2','C58.2','C60.2','C63.2','C78.2','U11.5','U11.10']]
    for group in groups:require(len({pins[key] for key in group})==1,'mixer PCB net '+str(group))
    require(len({pins[g[0]] for g in groups})==len(groups),'distinct selected mixer nets')
    components={'R22':'27K','R25':'27K','R28':'15K','R31':'15K','R29':'47K','R30':'47K','R23':'10K','R24':'10K',
        'R35':'2.2K','R36':'10K','R37':'10K','R32':'1.5K','R33':'1.5K','C49':'1000p','C54':'1000p',
        'C57':'4700p','C58':'2200p','C60':'2200p','C63':'1000p','C78':'1000p','U11':'NJM3403A'}
    text=(ROOT/'reference/snark-barker/SnarkBarker.sch').read_text(encoding='utf-8');parts={}
    for block in text.split('$Comp\n')[1:]:
        ref=re.search(r'^F 0 "([^"]+)"',block,re.M);value=re.search(r'^F 1 "([^"]+)"',block,re.M)
        if ref and value:parts[ref[1]]=value[1]
    with (ROOT/'reference/snark-barker/SnarkBarker.csv').open(encoding='utf-8',newline='') as stream:
        bom={ref:row['Value'] for row in csv.DictReader(stream) for ref in row['Reference(s)'].split(', ')}
    for ref,value in components.items():require(parts[ref]==value and bom[ref]==value,'mixer part '+ref)
    lib=(ROOT/'reference/snark-barker/SnarkBarker-cache.lib').read_text(encoding='utf-8')
    saa=re.search(r'^DEF SAA1099 .*?^ENDDEF',lib,re.M|re.S)[0]
    require('X OUTR 4 ' in saa and 'X OUTL 5 ' in saa,'CMS channel identities in cached symbol')
    sys.path.insert(0,str(ROOT/'work/plot-deps'));import numpy as np
    a,b=continuous();a=np.array(a);b=np.array(b);values,vectors=np.linalg.eig(a);require(np.max(values.real)<0,'stable poles')
    spectral=nodal=0.0
    for rate in (192000,384000):
        e=vectors@np.diag(np.exp(values/rate))@np.linalg.inv(vectors);bd=np.linalg.solve(a,(e-np.eye(7))@b)
        table=np.array(transition(rate));spectral=max(spectral,float(np.max(np.abs(e-table[:,:7]))),float(np.max(np.abs(bd-table[:,7:]))))
    for hz in (0,10,100,1000,4000,8000,18000):
        solution=np.linalg.solve(2j*np.pi*hz*np.eye(7)-a,b);d,o,c=transfer(hz)
        expected_transfer=np.array([[d,o,c,0],[d,o,0,c]])
        nodal=max(nodal,float(np.max(np.abs(solution[5:]-expected_transfer))))
    require(spectral<1e-10 and nodal<1e-10,'independent exponential and impedance checks')
    return dict(result='pass',prior=prior,pcb_groups=len(groups),components=components,
        spectral_max_error=spectral,nodal_max_error=nodal,dc_gain=list(transfer(0)[i].real for i in range(3)),
        cms_reference='equivalent voltage = 1500 ohm * total injected current; digital source scale not established',
        source_sha256=sha(Path(__file__)),numpy_version=np.__version__)

if __name__=='__main__':
    import json
    print(json.dumps(verify_reference(),indent=2))
