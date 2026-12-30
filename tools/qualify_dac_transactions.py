#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Check snapshot isolation and cancellation without changing measured audio fixtures."""
import argparse,json,os,subprocess
from pathlib import Path
from qualify_card import ROOT,sha,require
from build_cleanup import remove_compiler_cache
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'local output');out.mkdir(parents=True,exist_ok=False)
core=ROOT/'rtl/analog/sb_dac_switched.sv';tb=ROOT/'tests/sb_dac_transaction_tb.sv';header=core.with_name('sb_dac_switched_coeffs.svh')
tracked=[core,tb,header,Path(__file__),ROOT/'tools/build_cleanup.py'];before={p.relative_to(ROOT).as_posix():sha(p) for p in tracked}
env=os.environ.copy();env['PATH']='C:/msys64/ucrt64/bin;C:/msys64/usr/bin;'+env['PATH'];env['VERILATOR_ROOT']=(ROOT/'work/toolchain/ucrt64/share/verilator').as_posix();runs=[]
for name,rate,mutate in [('192000',192000,False),('384000',384000,False),('negative-live-mute',192000,True)]:
    folder=out/name;folder.mkdir();(folder/'tmp').mkdir();env.update(TEMP=str(folder/'tmp'),TMP=str(folder/'tmp'),TMPDIR=str(folder/'tmp'))
    selected=core
    if mutate:
        text=core.read_text(encoding='utf-8');old='coefficient(held_mute,slot)';require(text.count(old)==1,'live-input mutation')
        selected=folder/core.name;selected.write_text(text.replace(old,'coefficient(mute,slot)'),encoding='utf-8')
    commands=[([ROOT/'work/toolchain/ucrt64/bin/verilator_bin.exe','--cc','--exe','--main','--timing','--assert','-Wno-fatal','--top-module','sb_dac_transaction_tb','--Mdir','obj_dir','-I'+str(header.parent),'-CFLAGS','-std=c++20 -D_GLIBCXX_USE_CXX11_ABI=0',f'-GSAMPLE_HZ={rate}',selected,tb],'compile.log'),
        (['C:/msys64/ucrt64/bin/mingw32-make.exe','-C','obj_dir','-f','Vsb_dac_transaction_tb.mk','-j2'],'build.log'),([folder/'obj_dir/Vsb_dac_transaction_tb.exe'],'simulation.log')]
    for command,logname in commands:
        with (folder/logname).open('w') as log:code=subprocess.run([str(x) for x in command],cwd=folder,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
        log=(folder/logname).read_text()
        require((code!=0 and 'captured metadata remains isolated' in log) if mutate and logname=='simulation.log' else code==0,log[-5000:])
        if logname=='build.log':remove_compiler_cache(folder)
    runs.append(dict(name=name,sample_hz=rate,result='rejected' if mutate else 'pass',log_sha256=sha(folder/'simulation.log'),source_sha256=sha(selected)))
    print('PASS DAC TRANSACTION CONTROL',name,flush=True)
require(before=={p.relative_to(ROOT).as_posix():sha(p) for p in tracked},'sources unchanged')
(out/'result.json').write_text(json.dumps(dict(result='pass',source_hashes=before,runs=runs),indent=2)+'\n',encoding='utf-8')
