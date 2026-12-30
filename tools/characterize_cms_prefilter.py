#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Finite tone-line study and independent exact-duration matrix checks."""
import argparse,csv,json
from pathlib import Path
from qualify_card import ROOT,sha,require
from cms_prefilter_model import system,matrix,FAST_HZ,np
from cms_alias_model import responses,tone_hz
from mixer_model import transfer

def check_matrix(selected):
    a,b=system();lam,v=np.linalg.eig(a);vi=np.linalg.inv(v);worst=0.0
    for clock in (50000000,28125000):
        for n in (clock//FAST_HZ,clock//FAST_HZ+1):
            e=v@np.diag(np.exp(lam*n/clock))@vi;g=np.linalg.solve(a,(e-np.eye(3))@b)
            independent=np.column_stack((e,g));worst=max(worst,float(np.max(np.abs(independent-selected(clock,n)))))
    require(worst<1e-12,'exact-duration matrix agrees with independent modal solution');return worst

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'local output');out.mkdir(parents=True,exist_ok=False)
    files=[Path(__file__)]+[ROOT/'tools'/n for n in ('cms_prefilter_model.py','cms_alias_model.py','mixer_model.py','dac_switched_model.py','qualify_card.py')]
    before={f.relative_to(ROOT).as_posix():sha(f) for f in files};(out/'inputs.json').write_text(json.dumps(dict(source_hashes=before),indent=2)+'\n',encoding='utf-8')
    error=check_matrix(matrix);controls=[]
    for name,mutant in [('negative-nominal-period',lambda c,n:matrix(c,c/FAST_HZ)),
        ('negative-omit-coupling',lambda c,n:matrix(c,n)*np.array([[1,0,1,1],[1,1,1,1],[1,1,1,1]]))]:
        try:check_matrix(mutant)
        except RuntimeError as exc:controls.append(dict(name=name,result='rejected',assertion=str(exc)))
        else:raise RuntimeError('matrix negative must fail')
    harmonics=np.arange(1,4096,2);dc=abs(transfer(0)[2]);table=[];summary={}
    for rate in (192000,384000):
        maxima={c:None for c in (1023,2047,4095)}
        for octave in range(8):
            for register in range(256):
                source=harmonics*tone_hz(octave,register);folded=(source+rate/2)%rate-rate/2
                mask=(source>rate/2)&(abs(folded)>=20)&(abs(folded)<=18000);f=source[mask];hs=harmonics[mask];alias=folded[mask]
                if not len(f):continue
                analog,digital,aperture=responses(f,FAST_HZ);candidate=2/(np.pi*hs)*abs(digital*aperture)/dc
                errors=2/(np.pi*hs)*abs(digital*aperture-analog)/dc
                for cap in maxima:
                    valid=np.flatnonzero(hs<=cap)
                    if not len(valid):continue
                    i=valid[np.argmax(errors[valid])]
                    row=dict(output_hz=rate,octave=octave,register=register,harmonic=int(hs[i]),source_hz=float(f[i]),alias_hz=float(abs(alias[i])),
                        error_db=float(20*np.log10(errors[i])),candidate_line_db=float(20*np.log10(candidate[i])))
                    if maxima[cap] is None or row['error_db']>maxima[cap]['error_db']:maxima[cap]=row
                    if cap==4095:table.append(row)
        require(all(maxima[c]==maxima[4095] for c in (1023,2047)),'finite worst error unchanged by harmonic limit')
        require(maxima[4095]['error_db']< -80,'finite fast-branch line error below engineering criterion')
        summary[str(rate)]=dict(worst_error=maxima[4095],harmonic_limits=[1023,2047,4095],
            scope='nominal uniform fast grid; finite single-tone sweep, not a bound for noise, transients or clock quantization')
    with (out/'sweep.csv').open('w',newline='',encoding='utf-8') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(table[0]));writer.writeheader();writer.writerows(table)
    require(before=={f.relative_to(ROOT).as_posix():sha(f) for f in files},'sources unchanged')
    result=dict(result='pass',source_hashes=before,modal_matrix_max_error=error,matrix_controls=controls,sweep=summary,
        configurations=4096,fast_hz=FAST_HZ,sweep_sha256=sha(out/'sweep.csv'),board_test=False)
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8');print('PASS fast CMS finite spectral study',summary,flush=True)
if __name__=='__main__':main()
