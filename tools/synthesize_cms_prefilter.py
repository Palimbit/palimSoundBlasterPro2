#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Area of isolated fast CMS branch, including its three-bit aperture divider."""
import argparse,json,os,subprocess
from pathlib import Path
from qualify_card import ROOT,sha,require

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'local output');out.mkdir(parents=True,exist_ok=False)
    names=['rtl/analog/sb_cms_prefilter.sv','rtl/analog/sb_audio_fast_aperture.sv','rtl/analog/sb_cms_prefilter_coeffs.svh','synth/cms_prefilter_area.tcl','tools/cms_prefilter_model.py','tools/qualify_card.py']
    files=[ROOT/n for n in names]+[Path(__file__)];before={f.relative_to(ROOT).as_posix():sha(f) for f in files}
    (out/'inputs.json').write_text(json.dumps(dict(source_hashes=before),indent=2)+'\n',encoding='utf-8')
    env=os.environ.copy();(out/'tmp').mkdir();env.update(TEMP=str(out/'tmp'),TMP=str(out/'tmp'),TMPDIR=str(out/'tmp'))
    for target in ('cv','civ'):
        for clock in (50000000,28125000):
            for rate in (192000,384000):
                key=f'{target}-{clock}-{rate}';folder=out/key;folder.mkdir();print('SYNTH PREFILTER',key,flush=True)
                with (folder/'quartus.log').open('w') as log:
                    code=subprocess.run(['C:/intelFPGA_lite/21.1/quartus/bin64/quartus_sh.exe','-t',str(ROOT/'synth/cms_prefilter_area.tcl'),target,str(clock),str(rate)],cwd=folder,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
                require(code==0,(folder/'quartus.log').read_text()[-5000:]);require(before=={f.relative_to(ROOT).as_posix():sha(f) for f in files},'sources unchanged')
                report=(folder/'reports/sb_cms_prefilter_area.map.rpt').read_text();require('276027' not in report,'no ambiguous memory')
                (folder/'sources.json').write_text(json.dumps(dict(sources=before,top='sb_cms_prefilter',clock_hz=clock,output_hz=rate,fast_hz=1536000,
                    fitter_run=False,timing_closed=False,board_test=False,scope='isolated stereo CMS branch including fast averaging; no synthesizer or other audio branch'),indent=2)+'\n',encoding='utf-8')
                print((folder/'reports/sb_cms_prefilter_area.map.summary').read_text(),flush=True)
if __name__=='__main__':main()
