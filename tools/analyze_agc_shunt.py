#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Explain small-signal shunt sensitivity with the documented C38, ideal amps."""
import argparse,csv,json,math
from pathlib import Path
from mic_model import np,system
from mic_reference import verify
from qualify_card import ROOT,require,sha

def ratio(hz,g,c=10e-6):
    s=2j*math.pi*hz;return (1+s*10000*c)/(1+10000*g+s*10000*c)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args();out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'local output');out.mkdir(parents=True,exist_ok=False)
    sources=[Path(__file__),ROOT/'tools/mic_model.py',ROOT/'tools/mic_reference.py'];hashes={p.relative_to(ROOT).as_posix():sha(p) for p in sources};reference=verify();records=[];worst=0.
    for hz in np.geomspace(20,18000,101):
        a,b=system();plain=np.linalg.solve(2j*math.pi*hz*np.eye(5)-a,b)[-1]
        for g in (.0001,.001,.01,.1):
            a,b=system(g);loaded=np.linalg.solve(2j*math.pi*hz*np.eye(5)-a,b)[-1];predicted=ratio(float(hz),g);worst=max(worst,abs(loaded/plain-predicted))
            records.append(dict(hz=float(hz),shunt_ohms=1/g,change_db=20*math.log10(abs(predicted))))
    require(worst<1e-10,'shunt transfer vs five-state solution');targets=[]
    for hz in (100,1000,4000):
        x=2*math.pi*hz*10000*10e-6;g=(math.sqrt(2+x*x)-1)/10000
        require(abs(abs(ratio(hz,g))-1/math.sqrt(2))<1e-12,'half-power shunt root')
        targets.append(dict(hz=hz,half_power_shunt_ohms=1/g,capacitor_reactance_ohms=1/(2*math.pi*hz*10e-6)))
    wrong=abs(ratio(1000,.001,10e-9)-ratio(1000,.001));require(wrong>.5,'wrong C38 sensitivity control')
    with (out/'response.csv').open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=list(records[0]));w.writeheader();w.writerows(records)
    require(hashes=={p.relative_to(ROOT).as_posix():sha(p) for p in sources},'shunt analysis sources unchanged')
    result=dict(result='pass',source_hashes=hashes,reference=reference,points=len(records),max_complex_ratio_difference=float(worst),half_power_targets=targets,
        diagnostic_1k_1kohm_change_db=20*math.log10(abs(ratio(1000,.001))),negative_controls=[dict(name='C38-10n-instead-of-10u',result='rejected',complex_ratio_difference=wrong)],response_sha256=sha(out/'response.csv'),
        scope='Linearized fixed resistive shunt only; does not replace the nonlinear BJT or establish measured AGC attenuation.')
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8');print('PASS shunt sensitivity',targets,result['diagnostic_1k_1kohm_change_db'])
if __name__=='__main__':main()
