#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Authored full audio path area; native engines/firmware excluded."""
import argparse,json,os,subprocess
from pathlib import Path
from qualify_card import ROOT,sha,require

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'local output');out.mkdir(parents=True,exist_ok=False)
    tracked=list((ROOT/'rtl/analog').glob('*.sv'))+list((ROOT/'rtl/analog').glob('*.svh'))+[ROOT/'synth/audio_chain_area.tcl',Path(__file__)]
    before={f.relative_to(ROOT).as_posix():sha(f) for f in tracked};(out/'inputs.json').write_text(json.dumps(dict(source_hashes=before),indent=2)+'\n',encoding='utf-8')
    env=os.environ.copy();(out/'tmp').mkdir();env.update(TEMP=str(out/'tmp'),TMP=str(out/'tmp'),TMPDIR=str(out/'tmp'))
    for target in ('cv','civ'):
        for clock in (50000000,28125000):
            for rate in (384000,):
                folder=out/f'{target}-{clock}-{rate}';folder.mkdir();print('SYNTH AUDIO CHAIN',folder.name,flush=True)
                with (folder/'quartus.log').open('w') as log:code=subprocess.run(['C:/intelFPGA_lite/21.1/quartus/bin64/quartus_sh.exe','-t',str(ROOT/'synth/audio_chain_area.tcl'),target,str(clock),str(rate)],cwd=folder,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
                require(code==0,(folder/'quartus.log').read_text()[-5000:]);require(before=={f.relative_to(ROOT).as_posix():sha(f) for f in tracked},'synthesis source identities')
                require('276027' not in (folder/'reports/sb_audio_chain_area.map.rpt').read_text(),'no ambiguous inferred RAM')
                (folder/'sources.json').write_text(json.dumps(dict(sources=before,top='sb_audio_chain',clock_hz=clock,output_hz=rate,pcm_hz=48000,fitter_run=False,timing_closed=False,board_test=False,scope='authored full audio-to-PCM chain; MCU and native OPL/CMS engines excluded'),indent=2)+'\n',encoding='utf-8')
                print((folder/'reports/sb_audio_chain_area.map.summary').read_text(),flush=True)
if __name__=='__main__':main()
