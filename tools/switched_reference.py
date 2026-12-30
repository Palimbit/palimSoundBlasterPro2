#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent spectral/nodal checks and selected PCB connectivity evidence."""
import csv,re,sys
from pathlib import Path
from qualify_card import ROOT,sha,require
from dac_topology import verify
from dac_switched_model import continuous,transition,expm,multiply,coupling
from dac_linear_model import analog

def blocks(text,kind):
    for match in re.finditer(r'\('+re.escape(kind)+r'\s',text):
        start=match.start();depth=0;quoted=False;escape=False
        for end in range(start,len(text)):
            c=text[end]
            if escape:escape=False;continue
            if quoted and c=='\\':escape=True;continue
            if c=='"':quoted=not quoted
            if quoted:continue
            if c=='(':depth+=1
            elif c==')':
                depth-=1
                if depth==0:yield text[start:end+1];break

def pcb_pins():
    text=(ROOT/'reference/snark-barker/SnarkBarker.kicad_pcb').read_text(encoding='utf-8');pins={}
    for block in blocks(text,'module'):
        ref=re.search(r'\(fp_text reference ([^\s)]+)',block)[1].strip('"')
        for pad in blocks(block,'pad'):
            number=re.search(r'^\(pad ([^\s)]+)',pad)[1].strip('"');net=re.search(r'\(net (\d+) ',pad)
            if net:pins[ref+'.'+number]=int(net[1])
    return pins

def verify_reference():
    topology=verify();pins=pcb_pins()
    expected={'C42':'10uF 16V','R4':'10K','C36':'1000p','R27':'27K','C52':'330p','T1':'2N3904'}
    text=(ROOT/'reference/snark-barker/SnarkBarker.sch').read_text(encoding='utf-8');parts={}
    for block in text.split('$Comp\n')[1:]:
        ref=re.search(r'^F 0 "([^"]+)"',block,re.M);value=re.search(r'^F 1 "([^"]+)"',block,re.M)
        if ref and value:parts[ref[1]]=value[1]
    bom={}
    with (ROOT/'reference/snark-barker/SnarkBarker.csv').open(encoding='utf-8',newline='') as stream:
        for entry in csv.DictReader(stream):
            for ref in entry['Reference(s)'].split(', '):bom[ref]=entry['Value']
    for ref,value in expected.items():require(parts[ref]==value and bom[ref]==value,'coupling/mute component '+ref)
    # These are connectivity facts only; no third-party PCB/netlist is emitted.
    groups=[['U11.8','C42.1'],['C42.2','R4.2'],['R4.1','C36.1','S2.1A'],['C36.2','S2.3','T1.1'],
        ['T1.3','R10.1','R11.2','C51.2'],['T1.2','C52.2','R27.2'],['R27.1','U13.21']]
    for group in groups:require(len({pins[key] for key in group})==1,'PCB selected net '+str({key:pins[key] for key in group}))
    require(len({pins[group[0]] for group in groups})==len(groups),'PCB distinct nets')
    sys.path.insert(0,str(ROOT/'work/plot-deps'));import numpy as np
    error=0.0
    for rate in (192000,384000):
        for mute in (False,True):
            a,b=continuous(mute);a=np.array(a);b=np.array(b);n=len(b)
            values,vectors=np.linalg.eig(a);e=vectors@np.diag(np.exp(values/rate))@np.linalg.inv(vectors)
            bd=np.linalg.solve(a,(e-np.eye(n))@b)
            table=np.array(transition(rate,mute));sub=table[1:,1:5] if mute else table[:,:5]
            error=max(error,float(np.max(np.abs(e-sub))))
            if not mute:error=max(error,float(np.max(np.abs(bd-table[:,5]))))
            require(np.max(np.abs(e.imag))<1e-12,'real spectral reconstruction')
    require(error<1e-10,'Taylor and independent eigensystem exponential agree')
    nodal_error=0.0
    a,b=continuous(False);a=np.array(a);b=np.array(b)
    for hz in (1,10,100,1000,4000,8000,18000):
        solution=np.linalg.solve(2j*np.pi*hz*np.eye(5)-a,b);lp,mix=analog(hz)
        nodal_error=max(nodal_error,abs(solution[1]-lp),abs(solution[2]-lp*mix),abs(solution[4]-lp*mix*coupling(hz)))
    require(nodal_error<1e-10,'state equations agree with separate transfer functions')
    return dict(result='pass',prior_topology=topology,pcb_groups=len(groups),pcb_sha256=sha(ROOT/'reference/snark-barker/SnarkBarker.kicad_pcb'),
        spectral_max_error=error,nodal_max_error=nodal_error,load_ohms=10000,load_status='explicit assumed termination; S2 total resistance not established here',
        components=expected,numpy_version=np.__version__,source_sha256=sha(Path(__file__)))

if __name__=='__main__':
    import json
    print(json.dumps(verify_reference(),indent=2))
