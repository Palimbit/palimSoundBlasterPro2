#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Area only for the default 4V output reference, not for the combined card."""
import argparse,json,os,subprocess
from pathlib import Path
from qualify_card import ROOT,sha,require
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'local output');out.mkdir(parents=True,exist_ok=False)
files=[ROOT/'rtl/analog/sb_audio_normalize.sv',ROOT/'synth/audio_normalize_area.tcl',ROOT/'tools/qualify_card.py',Path(__file__)]
before={p.relative_to(ROOT).as_posix():sha(p) for p in files};(out/'inputs.json').write_text(json.dumps(dict(source_hashes=before),indent=2)+'\n',encoding='utf-8')
env=os.environ.copy();(out/'tmp').mkdir();env.update(TEMP=str(out/'tmp'),TMP=str(out/'tmp'),TMPDIR=str(out/'tmp'))
for target in ('cv','civ'):
    folder=out/target;folder.mkdir();print('SYNTH NORMALIZE',target,flush=True)
    with (folder/'quartus.log').open('w') as log:
        code=subprocess.run(['C:/intelFPGA_lite/21.1/quartus/bin64/quartus_sh.exe','-t',str(ROOT/'synth/audio_normalize_area.tcl'),target],cwd=folder,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
    require(code==0,(folder/'quartus.log').read_text()[-5000:]);require(before=={p.relative_to(ROOT).as_posix():sha(p) for p in files},'sources unchanged')
    report=(folder/'reports/sb_audio_normalize_area.map.rpt').read_text();require('276027' not in report,'no ambiguous RAM')
    (folder/'sources.json').write_text(json.dumps(dict(sources=before,top='sb_audio_normalize',full_scale_volts=4,fitter_run=False,timing_closed=False,board_test=False,scope='isolated normalizer, default 4V reference only'),indent=2)+'\n',encoding='utf-8')
    print((folder/'reports/sb_audio_normalize_area.map.summary').read_text(),flush=True)
