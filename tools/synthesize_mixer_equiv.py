#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Area-only estimate for the isolated sparse equivalent mixer."""
import argparse,json,os,subprocess
from pathlib import Path
from qualify_card import ROOT,sha,require
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'local output');out.mkdir(parents=True,exist_ok=False)
files=[ROOT/n for n in ('rtl/analog/sb_mixer_equiv.sv','rtl/analog/sb_mixer_equiv_coeffs.svh','synth/mixer_equiv_area.tcl','tools/mixer_model.py','tools/dac_switched_model.py','tools/dac_linear_model.py','tools/qualify_card.py')]+[Path(__file__)]
before={p.relative_to(ROOT).as_posix():sha(p) for p in files}
(out/'input_manifest.json').write_text(json.dumps(dict(source_hashes=before),indent=2)+'\n',encoding='utf-8')
env=os.environ.copy();(out/'tmp').mkdir();env.update(TEMP=str(out/'tmp'),TMP=str(out/'tmp'),TMPDIR=str(out/'tmp'))
for target in ('cv','civ'):
    for rate in (192000,384000):
        folder=out/f'{target}-{rate}';folder.mkdir();print('SYNTH MIXER',target,rate,flush=True)
        with (folder/'quartus.log').open('w') as log:
            code=subprocess.run(['C:/intelFPGA_lite/21.1/quartus/bin64/quartus_sh.exe','-t',str(ROOT/'synth/mixer_equiv_area.tcl'),target,str(rate)],cwd=folder,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
        require(code==0,(folder/'quartus.log').read_text()[-6000:])
        require(before=={p.relative_to(ROOT).as_posix():sha(p) for p in files},'sources unchanged')
        report=(folder/'reports/sb_mixer_equiv_area.map.rpt').read_text();require('276027' not in report,'no ambiguous RAM')
        (folder/'source_manifest.json').write_text(json.dumps(dict(sources=before,top='sb_mixer_equiv',sample_hz=rate,firmware_used=False,
            scope='isolated equivalent mixer; physical-unit source inputs, digital scales not calibrated',fitter_run=False,timing_closed=False,board_test=False),indent=2)+'\n',encoding='utf-8')
        print((folder/'reports/sb_mixer_equiv_area.map.summary').read_text(),flush=True)
