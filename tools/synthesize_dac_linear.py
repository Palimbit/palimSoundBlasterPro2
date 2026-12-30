#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Analysis and Synthesis of the isolated linear path, not a whole-card estimate."""
import argparse,json,os,subprocess
from pathlib import Path
from qualify_card import ROOT,sha,require

p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'local output');out.mkdir(parents=True,exist_ok=False)
sources=sorted((ROOT/'rtl/analog').glob('*.sv'))+[ROOT/'synth/dac_linear_area.tcl',Path(__file__),ROOT/'tools/dac_linear_model.py']
before={p.relative_to(ROOT).as_posix():sha(p) for p in sources}
env=os.environ.copy();(out/'tmp').mkdir();env.update(TEMP=str(out/'tmp'),TMP=str(out/'tmp'),TMPDIR=str(out/'tmp'))
for target in ('cv','civ'):
    for rate in (192000,384000):
        folder=out/f'{target}-{rate}';folder.mkdir();print('SYNTHESIZE DAC',target,rate,flush=True)
        with (folder/'quartus.log').open('w') as log:
            code=subprocess.run(['C:/intelFPGA_lite/21.1/quartus/bin64/quartus_sh.exe','-t',str(ROOT/'synth/dac_linear_area.tcl'),target,str(rate)],cwd=folder,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
        require(code==0,(folder/'quartus.log').read_text()[-6000:])
        require(before=={p.relative_to(ROOT).as_posix():sha(p) for p in sources},'sources unchanged')
        report=(folder/'reports/sb_dac_linear_area.map.rpt').read_text();require('276027' not in report,'no ambiguous RAM')
        (folder/'source_manifest.json').write_text(json.dumps(dict(sources=before,top='sb_dac_linear',sample_hz=rate,
            scope='isolated optional DAC linear path; existing card not included',firmware_used=False,
            fitter_run=False,timing_closed=False,board_test=False),indent=2)+'\n',encoding='utf-8')
        print((folder/'reports/sb_dac_linear_area.map.summary').read_text(),flush=True)
