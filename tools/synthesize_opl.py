#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Area-only full-card synthesis with verified existing OPL2 consumed read-only."""
import argparse,json,os,shutil,subprocess
from pathlib import Path
from qualify_card import ROOT,sha,require
from opl_context import inspect_context
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True)
p.add_argument('--stage',type=Path)
a=p.parse_args();out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'output under build');out.mkdir(parents=True,exist_ok=False)
external,context=inspect_context(a.stage)
deps=ROOT/'build/mcu-deps';manifest=json.loads((deps/'manifest.json').read_text());ref=ROOT/'reference/jtcores'
for rel,digest in manifest['sources'].items():require(sha(ref/rel)==digest,'JT8051 '+rel)
cms=json.loads((ROOT/'docs/cms-dependency.json').read_text())
for name,digest in cms['files'].items():require(sha(ROOT/'reference/saa1099'/name)==digest,'CMS '+name)
local=sorted((ref/'modules/jt8051/hdl').glob('*.v'))+sorted((ROOT/'rtl/card').glob('*.sv'))+sorted((ROOT/'rtl/opl').glob('*.sv'))+[
    ROOT/'reference/saa1099/saa1099.sv',ROOT/'rtl/mcu/sb_mcu_iram.sv',ROOT/'rtl/sb_dsp.sv',ROOT/'synth/opl_area.tcl',Path(__file__),ROOT/'tools/opl_context.py']
before={x.relative_to(ROOT).as_posix():sha(x) for x in local}
env=os.environ.copy();(out/'tmp').mkdir();env.update(TEMP=str(out/'tmp'),TMP=str(out/'tmp'),TMPDIR=str(out/'tmp'))
for target in ('cv','civ'):
    folder=out/target;folder.mkdir()
    (folder/'external-sources.txt').write_text(''.join(p.as_posix()+'\n' for p in external))
    for name,digest in manifest['generated'].items():require(sha(deps/name)==digest,'microcode '+name);shutil.copy2(deps/name,folder/name)
    with (folder/'quartus.log').open('w') as log:
        code=subprocess.run(['C:/intelFPGA_lite/21.1/quartus/bin64/quartus_sh.exe','-t',str(ROOT/'synth/opl_area.tcl'),target],cwd=folder,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
    require(code==0,(folder/'quartus.log').read_text()[-6000:])
    require(before=={p.relative_to(ROOT).as_posix():sha(p) for p in local},'local source hashes')
    for path,digest in context['sources'].items():require(sha(path)==digest,'external source unchanged')
    report=(folder/'reports/sb_opl_area.map.rpt').read_text()
    require('276027' not in report,'ambiguous RAM warning 276027 requires implementation validation')
    if target=='civ':
        for bank in ('operator_out_mem','phase_acc_mem','feedback_mem'):
            require(any('Info (276006):' in line and bank in line and 'logic' in line for line in report.splitlines()),
                'state bank must be implemented in logic: '+bank)
    (folder/'source_manifest.json').write_text(json.dumps(dict(sources=before,context=context,generated=manifest['generated'],
        top='sb_card_opl_system',external_program_rom=True,firmware_used=False,opl_and_cms_included=True,
        state_banks_in_logic=['operator_out_mem','phase_acc_mem','feedback_mem'] if target=='civ' else [],
        fitter_run=False,timing_closed=False,board_test=False,external_sources_copied=False),indent=2)+'\n')
    print((folder/'reports/sb_opl_area.map.summary').read_text(),flush=True)
