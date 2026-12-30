#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Area and RAM inference reports for isolated decimation; no fitter or timing."""
import argparse,json,os,subprocess
from pathlib import Path
from qualify_card import ROOT,sha,require
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'local output');out.mkdir(parents=True,exist_ok=False)
files=[ROOT/n for n in ('rtl/analog/sb_audio_decimator.sv','rtl/analog/sb_audio_decimator_coeffs.svh','synth/audio_decimator_area.tcl','tools/audio_decimator_model.py','tools/qualify_card.py')]+[Path(__file__)]
before={p.relative_to(ROOT).as_posix():sha(p) for p in files};(out/'inputs.json').write_text(json.dumps(dict(source_hashes=before),indent=2)+'\n',encoding='utf-8')
env=os.environ.copy();(out/'tmp').mkdir();env.update(TEMP=str(out/'tmp'),TMP=str(out/'tmp'),TMPDIR=str(out/'tmp'))
for target in ('cv','civ'):
    for ratio in (2,4,8):
        folder=out/f'{target}-{ratio}';folder.mkdir();print('SYNTH DECIMATOR',target,ratio,flush=True)
        with (folder/'quartus.log').open('w') as log:
            code=subprocess.run(['C:/intelFPGA_lite/21.1/quartus/bin64/quartus_sh.exe','-t',str(ROOT/'synth/audio_decimator_area.tcl'),target,str(ratio)],cwd=folder,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
        require(code==0,(folder/'quartus.log').read_text()[-6000:]);require(before=={p.relative_to(ROOT).as_posix():sha(p) for p in files},'sources unchanged')
        report=(folder/'reports/sb_audio_decimator_area.map.rpt').read_text();require('276027' not in report,'no ambiguous RAM')
        require('history_left' in report and 'history_right' in report and 'altsyncram' in report,'history inferred as vendor memory megafunctions')
        (folder/'sources.json').write_text(json.dumps(dict(sources=before,top='sb_audio_decimator',decimation=ratio,fitter_run=False,timing_closed=False,board_test=False,
            scope='isolated export FIR; synchronous RAM inference inspected separately; no native-source conversion'),indent=2)+'\n',encoding='utf-8')
        print((folder/'reports/sb_audio_decimator_area.map.summary').read_text(),flush=True)
