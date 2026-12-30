#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Sound Blaster Pro 2 FM adapter over the prepared OPL3 stage: simulation."""
import argparse, hashlib, json, os, subprocess, sys
from pathlib import Path
from build_cleanup import remove_compiler_cache
ROOT=Path(__file__).resolve().parents[1]
ADAPTER=ROOT/'rtl/opl/sb_pro_opl3.sv'
# Each mutation of the adapter must make the suite fail at the named check.
CONTROLS={
    'opl2-status':("io_rdata={timer_status[7:5],5'b00000};","io_rdata=timer_status;",'status at rest is 00h'),
    'one-bank':("registers.valid=1;registers.bank_num=bank;registers.address=index;","registers.valid=1;registers.bank_num=1'b0;registers.address=index;",'left only'),
    'bank1-timers':(".write_valid(data_write && !bank)",".write_valid(data_write)",'bank 1 register 04h does not start a timer'),
    'status-everywhere':("if(io_selected && active && chip_addr==0)","if(io_selected && active)",'address 1 reads FFh'),
}
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--output',type=Path,required=True)
p.add_argument('--stage',type=Path,default=ROOT/'build/opl3-deps')
p.add_argument('--clock',type=int,default=50000000)
p.add_argument('--negative-controls',action='store_true')
a=p.parse_args();out=a.output.resolve()
assert out.is_relative_to(ROOT/'build');out.mkdir(parents=True,exist_ok=False)
# The stage must be the one config/opl3-dependency.json describes.
subprocess.run([sys.executable,str(ROOT/'tools/prepare_opl3.py'),'--output',str(a.stage)],check=True,stdout=subprocess.DEVNULL)
spec=json.loads((ROOT/'config/opl3-dependency.json').read_text())
stage=[a.stage/x['staged'] for x in spec['files']]
env=os.environ.copy();env['PATH']='C:/msys64/ucrt64/bin;C:/msys64/usr/bin;'+env['PATH']
env['VERILATOR_ROOT']=(ROOT/'work/toolchain/ucrt64/share/verilator').as_posix()
exe=ROOT/'work/toolchain/ucrt64/bin/verilator_bin.exe'
authored=[ROOT/'rtl/opl/adlib/pcs86_adlib_timers.sv',ADAPTER,ROOT/'tests/sb_pro_opl3_tb.sv']
sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
def simulate(folder,adapter):
    folder.mkdir(parents=True);temp=folder/'tmp';temp.mkdir()
    e=dict(env,TEMP=str(temp),TMP=str(temp),TMPDIR=str(temp))
    def run(command,log):
        with (folder/log).open('w') as f:
            return subprocess.run([str(x) for x in command],cwd=folder,env=e,stdout=f,stderr=subprocess.STDOUT).returncode
    sources=stage+[adapter if x==ADAPTER else x for x in authored]
    args=[exe,'--cc','--exe','--main','--timing','--assert','-Wno-fatal','--top-module','sb_pro_opl3_tb',
          '--Mdir','obj_dir','-CFLAGS','-std=c++20 -D_GLIBCXX_USE_CXX11_ABI=0',f'-GCLOCK_HZ={a.clock}']+sources
    assert run(args,'compile.log')==0,(folder/'compile.log').read_text()[-6000:]
    assert run(['C:/msys64/ucrt64/bin/mingw32-make.exe','-C','obj_dir','-f','Vsb_pro_opl3_tb.mk','-j2'],'build.log')==0,(folder/'build.log').read_text()[-6000:]
    code=run([folder/'obj_dir/Vsb_pro_opl3_tb.exe'],'simulation.log')
    remove_compiler_cache(folder)
    return code,(folder/'simulation.log').read_text()
code,log=simulate(out/'reference',ADAPTER)
assert code==0 and 'PASS PRO OPL3' in log,log[-5000:]
summary=next(x for x in log.splitlines() if x.startswith('PASS PRO OPL3'))
result=dict(result='pass',summary=summary,upstream=spec['upstream'],commit=spec['commit'],
    patch_sha256=spec['preparation']['patch_sha256'],clock_hz=a.clock,
    source_hashes={x.relative_to(ROOT).as_posix():sha(x) for x in authored+[Path(__file__).resolve()]},
    hardware_test=False,compared_with_real_chip=False,negative_controls={})
print(summary,flush=True)
if a.negative_controls:
    text=ADAPTER.read_text()
    for name,(old,new,expected) in CONTROLS.items():
        assert text.count(old)==1,name
        folder=out/('negative-'+name);folder.mkdir()
        mutant=folder/'sb_pro_opl3.sv';mutant.write_text(text.replace(old,new))
        code,log=simulate(folder/'run',mutant)
        assert code!=0 and expected in log,(name,log[-2500:])
        result['negative_controls'][name]=dict(result='rejected',failed_check=expected,mutant_sha256=sha(mutant))
        print('REJECTED',name+':',expected,flush=True)
(out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
