#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Isolated ideal linear microphone path area; no nonlinear AGC, MCU or ROM."""
import argparse,json,os,subprocess
from pathlib import Path
from qualify_card import ROOT,sha,require
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args();out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'local output');out.mkdir(parents=True,exist_ok=False)
    tracked=[ROOT/n for n in ('rtl/analog/sb_mic_linear.sv','rtl/analog/sb_mic_linear_coeffs.svh','rtl/analog/sb_audio_fast_aperture.sv','synth/mic_linear_area.tcl')]+[Path(__file__)]
    before={p.relative_to(ROOT).as_posix():sha(p) for p in tracked};(out/'inputs.json').write_text(json.dumps(dict(source_hashes=before),indent=2)+'\n',encoding='utf-8')
    env=os.environ.copy();(out/'tmp').mkdir();env.update(TEMP=str(out/'tmp'),TMP=str(out/'tmp'),TMPDIR=str(out/'tmp'))
    for target in ('cv','civ'):
        for clock in (50000000,28125000):
            folder=out/f'{target}-{clock}';folder.mkdir();print('SYNTH MIC',folder.name,flush=True)
            with (folder/'quartus.log').open('w') as log:code=subprocess.run(['C:/intelFPGA_lite/21.1/quartus/bin64/quartus_sh.exe','-t',str(ROOT/'synth/mic_linear_area.tcl'),target,str(clock)],cwd=folder,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
            require(code==0,(folder/'quartus.log').read_text()[-5000:]);require(before=={p.relative_to(ROOT).as_posix():sha(p) for p in tracked},'mic synthesis sources unchanged')
            require('276027' not in (folder/'reports/sb_mic_linear_area.map.rpt').read_text(),'no ambiguous mic RAM')
            (folder/'sources.json').write_text(json.dumps(dict(sources=before,clock_hz=clock,top='sb_mic_linear',fitter_run=False,timing_closed=False,board_test=False,scope='isolated ideal linear microphone path, no AGC/MCU/ROM/platform'),indent=2)+'\n',encoding='utf-8')
if __name__=='__main__':main()
