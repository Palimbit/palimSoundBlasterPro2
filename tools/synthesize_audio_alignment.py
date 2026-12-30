#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthesis estimates of own OPL analog branch and tagged join separately."""
import argparse,json,os,subprocess
from pathlib import Path
from qualify_card import ROOT,sha,require

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'local output');out.mkdir(parents=True,exist_ok=False)
    names=['rtl/analog/sb_audio_fast_aperture.sv','rtl/analog/sb_opl_prefilter.sv','rtl/analog/sb_opl_prefilter_coeffs.svh','rtl/analog/sb_audio_frame_sum.sv','synth/audio_alignment_area.tcl','tools/opl_prefilter_model.py','tools/qualify_card.py']
    tracked=[ROOT/n for n in names]+[Path(__file__)];before={f.relative_to(ROOT).as_posix():sha(f) for f in tracked}
    (out/'inputs.json').write_text(json.dumps(dict(source_hashes=before),indent=2)+'\n',encoding='utf-8')
    env=os.environ.copy();(out/'tmp').mkdir();env.update(TEMP=str(out/'tmp'),TMP=str(out/'tmp'),TMPDIR=str(out/'tmp'))
    cases=[(t,'opl',c,r) for t in ('cv','civ') for c in (50000000,28125000) for r in (192000,384000)]+[(t,'join',0,0) for t in ('cv','civ')]
    for target,mode,clock,rate in cases:
        key=f'{target}-{mode}-{clock}-{rate}';folder=out/key;folder.mkdir();print('SYNTH AUDIO ALIGNMENT',key,flush=True)
        with (folder/'quartus.log').open('w') as log:
            code=subprocess.run(['C:/intelFPGA_lite/21.1/quartus/bin64/quartus_sh.exe','-t',str(ROOT/'synth/audio_alignment_area.tcl'),target,mode,str(clock),str(rate)],cwd=folder,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
        require(code==0,(folder/'quartus.log').read_text()[-5000:]);require(before=={f.relative_to(ROOT).as_posix():sha(f) for f in tracked},'sources unchanged')
        text=(folder/'reports/sb_audio_alignment_area.map.rpt').read_text();require('276027' not in text,'no ambiguous memory')
        (folder/'sources.json').write_text(json.dumps(dict(sources=before,top='sb_opl_prefilter' if mode=='opl' else 'sb_audio_frame_sum',
            mode=mode,clock_hz=clock,output_hz=rate,tag_bits=32,fitter_run=False,timing_closed=False,board_test=False,
            scope='isolated own block; native engines and full audio chain excluded'),indent=2)+'\n',encoding='utf-8')
        print((folder/'reports/sb_audio_alignment_area.map.summary').read_text(),flush=True)
if __name__=='__main__':main()
