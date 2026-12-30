#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Area-only synthesis of logical ISA card; ROM/OPL/CMS engines are external."""
import argparse,json,os,shutil,subprocess
from pathlib import Path
from qualify_card import ROOT,sha,require
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--output',type=Path,required=True)
a=p.parse_args();out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'output under build')
out.mkdir(parents=True,exist_ok=False)
deps=ROOT/'build/mcu-deps';manifest=json.loads((deps/'manifest.json').read_text());ref=ROOT/'reference/jtcores'
for rel,digest in manifest['sources'].items():require(sha(ref/rel)==digest,'JT8051 source '+rel)
cms=json.loads((ROOT/'docs/cms-dependency.json').read_text())
for name,digest in cms['files'].items():require(sha(ROOT/'reference/saa1099'/name)==digest,'CMS '+name)
sources=sorted((ref/'modules/jt8051/hdl').glob('*.v'))+sorted((ROOT/'rtl/card').glob('*.sv'))+[
    ROOT/'reference/saa1099/saa1099.sv',ROOT/'rtl/mcu/sb_mcu_iram.sv',ROOT/'rtl/sb_dsp.sv',ROOT/'synth/card_area.tcl',Path(__file__)]
before={x.relative_to(ROOT).as_posix():sha(x) for x in sources}
env=os.environ.copy();(out/'tmp').mkdir();env.update(TEMP=str(out/'tmp'),TMP=str(out/'tmp'),TMPDIR=str(out/'tmp'))
for target in ('cv','civ'):
    folder=out/target;folder.mkdir()
    for name,digest in manifest['generated'].items():
        require(sha(deps/name)==digest,'generated '+name);shutil.copy2(deps/name,folder/name)
    with (folder/'quartus.log').open('w') as log:
        code=subprocess.run(['C:/intelFPGA_lite/21.1/quartus/bin64/quartus_sh.exe','-t',
            str(ROOT/'synth/card_area.tcl'),target],cwd=folder,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
    require(code==0,(folder/'quartus.log').read_text()[-5000:])
    require(before=={x.relative_to(ROOT).as_posix():sha(x) for x in sources},'sources unchanged')
    report=(folder/'reports/sb_card_area.map.rpt').read_text()
    require('276027' not in report,'ambiguous inferred RAM warning')
    (folder/'source_manifest.json').write_text(json.dumps(dict(sources=before,generated=manifest['generated'],
        top='sb_card_isa',firmware_used=False,external_program_rom=True,
        excluded=['OPL2 synthesis','analog filters','electrical ISA interface'],
        fitter_run=False,timing_closed=False),indent=2)+'\n')
    print((folder/'reports/sb_card_area.map.summary').read_text(),flush=True)
