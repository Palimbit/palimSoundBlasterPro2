#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Reference-only nominal TEA transfer; no RTL, clipping curve or board model.

The manufacturer's APPROXIMATE gain formula omits the unity term of an ideal
non-inverting amplifier. We implement that stated approximation, not a newly
claimed transistor model. Output load cases are assumptions, not PCB parts.
"""
import argparse,csv,json,math
from pathlib import Path
from qualify_card import ROOT,sha,require
from volume_reference import verify_reference as verify_volume
from switched_reference import pcb_pins

INTERNAL_FEEDBACK=10000
INTERNAL_SERIES=50
EXTERNAL_FEEDBACK=270
FEEDBACK_CAP=47e-6
OUTPUT_CAP=470e-6
LOADS=(4,8,10000)

def feedback(hz,external=EXTERNAL_FEEDBACK):
    s=2j*math.pi*hz
    return INTERNAL_FEEDBACK/(external+INTERNAL_SERIES+1/(s*FEEDBACK_CAP))

def output_coupling(hz,load,cap=OUTPUT_CAP):
    s=2j*math.pi*hz
    return s*cap*load/(1+s*cap*load)

def verify_reference():
    prior=verify_volume();pins=pcb_pins()
    groups=[['U4.11','R1.1'],['R1.2','C2.1'],['U4.6','R2.1'],['R2.2','C13.1'],
        ['U4.15','C3.2'],['U4.14','C3.1','C4.1','C5.1','C6.1'],['C4.2','L2.1'],['L2.2','S1.2'],
        ['U4.2','C12.2'],['U4.3','C12.1','C11.1','C9.1','C10.1'],['C11.2','L1.1'],['L1.2','S1.1'],
        ['S1.3','C2.2','C13.2','C5.2','C6.2','C9.2','C10.2','P2.2'],['U4.16','P2.3']]
    for group in groups:require(len({pins[key] for key in group})==1,'power PCB net '+str(group))
    require(len({pins[g[0]] for g in groups})==len(groups),'separate power nets')
    expected={'R1':'270','R2':'270','C2':'47uF 16V','C13':'47uF 16V','C3':'100uF 16V','C12':'100uF 16V',
        'C4':'470uF 16V','C11':'470uF 16V','C5':'0.1u','C6':'0.1u','C9':'0.1u','C10':'0.1u','L1':'BEAD','L2':'BEAD','U4':'TEA2025B','S1':'OUT','P2':'L7809'}
    import re
    text=(ROOT/'reference/snark-barker/SnarkBarker.sch').read_text(encoding='utf-8');parts={}
    for block in text.split('$Comp\n')[1:]:
        ref=re.search(r'^F 0 "([^"]+)"',block,re.M);value=re.search(r'^F 1 "([^"]+)"',block,re.M)
        if ref and value:parts[ref[1]]=value[1]
    with (ROOT/'reference/snark-barker/SnarkBarker.csv').open(encoding='utf-8',newline='') as stream:
        bom={ref:row['Value'] for row in csv.DictReader(stream) for ref in row['Reference(s)'].split(', ')}
    for ref,value in expected.items():require(parts[ref]==value and bom[ref]==value,'power component '+ref)
    return dict(prior_volume=prior,pcb_groups=len(groups),components=expected,
        reference_sha256=sha(ROOT/'reference/snark-barker/SnarkBarker.kicad_pcb'),
        connector='S1 OUT is after U4 and output capacitors/ferrite beads; pre-U4 is an internal tap',
        external_load_status='assumed comparison cases only',input_branch='right channel U4.10 -> U4.15 -> C4 -> L2 -> S1.2')

def qualify_formula():
    """Independent pole/magnitude form and explicit deliberately wrong cases."""
    gain=INTERNAL_FEEDBACK/(EXTERNAL_FEEDBACK+INTERNAL_SERIES)
    fp=1/(2*math.pi*(EXTERNAL_FEEDBACK+INTERNAL_SERIES)*FEEDBACK_CAP)
    def check(fb,out):
        # Independent oracle fixed to checked board values, not mutant values.
        expected_gain=10000/(270+50);expected_pole=1/(2*math.pi*(270+50)*47e-6)
        error=0.0
        for hz in (.1,1,10,20,100,1000,10000,20000):
            expected=expected_gain*hz/math.hypot(hz,expected_pole)
            error=max(error,abs(abs(fb(hz))-expected))
            for load in (4,8,10000):
                fo=1/(2*math.pi*470e-6*load);expected=hz/math.hypot(hz,fo)
                error=max(error,abs(abs(out(hz,load))-expected))
        require(error<1e-12,'independent pole/magnitude form')
        return error
    error=check(feedback,output_coupling)
    controls=[]
    for name,fb,out in [('ignore-board-R270',lambda hz:feedback(hz,0),output_coupling),
        ('wrong-output-cap-x10',feedback,lambda hz,load:output_coupling(hz,load,47e-6)),
        ('substitute-line-load-for-speaker',feedback,lambda hz,load:output_coupling(hz,10000))]:
        try:check(fb,out)
        except RuntimeError as exc:
            require(str(exc)=='independent pole/magnitude form','specific arithmetic rejection')
            controls.append(dict(name=name,result='rejected',assertion=str(exc)))
        else:raise RuntimeError('negative arithmetic control must fail')
    return dict(independent_max_error=error,negative_controls=controls,approximate_midband_gain=gain,
        approximate_midband_db=20*math.log10(gain),feedback_pole_hz=fp,
        recommendation_boundary_db=36,below_recommended_gain=True,
        output_pole_hz={str(load):1/(2*math.pi*OUTPUT_CAP*load) for load in LOADS})

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    out=args.output.resolve();require(out.is_relative_to(ROOT/'build'),'local output');out.mkdir(parents=True,exist_ok=False)
    tracked=[Path(__file__)]+[ROOT/n for n in ('tools/volume_reference.py','tools/switched_reference.py','tools/dac_volume_model.py','tools/dac_switched_model.py','tools/dac_linear_model.py','tools/dac_topology.py','tools/qualify_card.py','config/fidelity-scope.json','docs/dac-volume-sources.json')]
    before={p.relative_to(ROOT).as_posix():sha(p) for p in tracked}
    (out/'inputs.json').write_text(json.dumps(dict(source_hashes=before),indent=2)+'\n',encoding='utf-8')
    reference=verify_reference();formula=qualify_formula()
    table=out/'response.csv'
    with table.open('w',newline='',encoding='utf-8') as stream:
        writer=csv.writer(stream);writer.writerow(('hz','feedback_gain_db','out_4ohm_db','out_8ohm_db','out_10kohm_db'))
        for i in range(601):
            hz=10**(-1+i*(math.log10(20000)+1)/600)
            writer.writerow([hz,20*math.log10(abs(feedback(hz)))]+[20*math.log10(abs(feedback(hz)*output_coupling(hz,load))) for load in LOADS])
    require(before=={p.relative_to(ROOT).as_posix():sha(p) for p in tracked},'sources unchanged')
    result=dict(result='pass',source_hashes=before,reference=reference,formula=formula,response_sha256=sha(table),
        scope='nominal approximate transfer only, not a validated TEA2025B or S1 behavioral model',
        source_pdf_sha256='b12c990f54a3008a472a3fb6d2c963f13942df68b5ca63d2bb1a9191c3acbfcc',
        source_url='https://www.st.com/resource/en/datasheet/tea2025.pdf',source_sections=['figure 1','2.3.1','2.4'],
        rtl_changed=False,firmware_used=False,board_test=False,not_modelled=['closed-loop stability','unity gain term','bootstrap dynamics','clipping','output impedance','ferrite impedance','parallel stability capacitors with nonzero driver impedance','noise','speaker impedance versus frequency','thermal behavior','supply ramp'])
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(formula,indent=2));print('PASS nominal characterization; not an RTL/board validation')
if __name__=='__main__':main()
