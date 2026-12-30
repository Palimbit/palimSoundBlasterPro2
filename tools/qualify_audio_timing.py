#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Arithmetic oracle and real host reset-chain tests; preserve external sources."""
import argparse
import json
from pathlib import Path
import shutil
from qualify_card import ROOT,sha,require
from qualify_audio_economy import run,environment


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--stage',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--negative-controls',action='store_true')
    a=p.parse_args();out=a.output.resolve();stage=a.stage.resolve()
    require(out.is_relative_to(ROOT/'build'),'local output');out.mkdir(parents=True,exist_ok=False)
    stable=Path(json.loads((stage/'snark-stage.json').read_text())['stable_stage'])
    sources=[ROOT/'rtl/analog/sb_audio_mac_pipeline.sv',ROOT/'tests/sb_audio_mac_tb.sv']
    host=[stable/name for name in ('pcs86_lowram_router.sv','pcs86_cpu_read_buffer.sv',
        'pcs86_bios_transaction_cdc.v','pcs86_fast_lowram.sv','pcs86_fast_sdram_clock_bridge.sv',
        'pcs86_posted_write.sv','pcs86_sdram_translated_word.v')]
    reset=ROOT/'tests/sb_mister_reset_tb.sv'
    deps=ROOT/'build/mcu-deps';jt=json.loads((deps/'manifest.json').read_text())
    mcu=[ROOT/'reference/jtcores'/name for name in jt['sources'] if Path(name).suffix=='.v' and Path(name).parent.name=='hdl']
    mcu+=[ROOT/name for name in ('rtl/card/sb_card_mcu.sv','rtl/card/sb_card_bridge.sv',
        'rtl/mcu/sb_mcu_iram.sv','tests/sb_mcu_cen_tb.sv')]
    for name,digest in jt['generated'].items():
        require(sha(deps/name)==digest,'generated MCU '+name);shutil.copy2(deps/name,out/name)
    tracked=sources+host+mcu+[reset,Path(__file__),ROOT/'synth/mister_snark.sdc',
        ROOT/'reference/jtcores/modules/jt8051/syn/timing.sdc',
        ROOT/'tools/qualify_audio_economy.py',ROOT/'tools/qualify_card.py']
    before={str(path):sha(path) for path in tracked};env=environment()
    iverilog=ROOT/'work/icarus/ucrt64/bin/iverilog.exe';vvp=iverilog.with_name('vvp.exe')
    summaries=[]
    def execute(top,selected,name,failure=None):
        executable=out/(name+'.vvp')
        run([iverilog,'-g2012','-DSIMULATION','-I',out,'-s',top,'-o',executable]+selected,out,name+'-compile.log',env)
        return run([vvp,executable],out,name+'.log',env,failure)
    summaries.append(execute('sb_audio_mac_tb',sources,'mac'))
    summaries.append(execute('sb_mister_reset_tb',host+[reset],'reset'))
    summaries.append(execute('sb_mcu_cen_tb',mcu,'mcu-cen'))
    negative=[]
    if a.negative_controls:
        mutant=out/'wrong-rounding.sv'
        text=sources[0].read_text();site="-ACC_BITS'(accumulator<0)"
        require(text.count(site)==1,'rounding mutation')
        mutant.write_text(text.replace(site,''))
        execute('sb_audio_mac_tb',[mutant,sources[1]],'negative-rounding','MAC oracle differs')
        negative.append(dict(name='negative-halfway bias removed',result='rejected',sha256=sha(mutant)))
        mutant=out/'early-release.sv'
        original=stable/'pcs86_lowram_router.sv';text=original.read_text()
        site="release_sync<={release_sync[0],1'b1}"
        require(text.count(site)==1,'reset mutation');mutant.write_text(text.replace(site,"release_sync<=2'b11"))
        execute('sb_mister_reset_tb',[mutant if f==original else f for f in host]+[reset],
            'negative-reset','reset release chain differs')
        negative.append(dict(name='host reset released after one edge',result='rejected',sha256=sha(mutant)))
    require(before=={str(path):sha(path) for path in tracked},'inputs unchanged')
    result=dict(result='pass',source_hashes=before,summaries=summaries,negative_controls=negative,
        host_files_read_only=True,physical_test=False)
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    print('PASS timing arithmetic/reset oracles; negative controls',len(negative))


if __name__=='__main__':main()
