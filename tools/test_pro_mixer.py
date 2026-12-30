#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Sound Blaster Pro mixer register model: simulation with negative controls."""
import argparse, hashlib, json, os, subprocess
from pathlib import Path
from build_cleanup import remove_compiler_cache
ROOT=Path(__file__).resolve().parents[1]
# Each mutation must make the suite fail at the named check.
CONTROLS={
    'stuck-bits':("level={v[5:3],1'b0,v[2:0],1'b0};","level={v[5:3],1'b1,v[2:0],1'b1};",'power-on: index 04 read'),
    'output-extra-bits':("R_OUTPUT:io_rdata={2'b00,output_filter_bypass,3'b000,stereo,1'b0};","R_OUTPUT:io_rdata={2'b00,output_filter_bypass,3'b100,stereo,1'b1};",'power-on: index 0e read'),
    'bit4-mirror':("if(io_selected && a_data)case(index)","if(io_selected && a_data)case(index&8'hef)",'no mirror 1Eh'),
    'mirror-reset':("else if(wr && a_data)case(index)","else if(wr && a_data)case(index&8'hfe)",'01h writes nothing'),
    'empty-reads-zero':("default:io_rdata=8'hff;","default:io_rdata=8'h00;",'no mirror 0Fh'),
    'no-reset':("R_RESET:begin defaults();reset_pulse<=1;end","R_RESET:reset_pulse<=1;",'reset at 00h'),
}
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--output',type=Path,required=True)
p.add_argument('--negative-controls',action='store_true')
a=p.parse_args();out=a.output.resolve()
assert out.is_relative_to(ROOT/'build');out.mkdir(parents=True,exist_ok=False)
env=os.environ.copy();env['PATH']='C:/msys64/ucrt64/bin;C:/msys64/usr/bin;'+env['PATH']
env['VERILATOR_ROOT']=(ROOT/'work/toolchain/ucrt64/share/verilator').as_posix()
exe=ROOT/'work/toolchain/ucrt64/bin/verilator_bin.exe'
rtl=ROOT/'rtl/card/sb_pro_mixer.sv';tb=ROOT/'tests/sb_pro_mixer_tb.sv'
sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
def simulate(folder,source):
    folder.mkdir();temp=folder/'tmp';temp.mkdir()
    e=dict(env,TEMP=str(temp),TMP=str(temp),TMPDIR=str(temp))
    def run(command,log):
        with (folder/log).open('w') as f:
            return subprocess.run([str(x) for x in command],cwd=folder,env=e,stdout=f,stderr=subprocess.STDOUT).returncode
    args=[exe,'--cc','--exe','--main','--timing','--assert','-Wno-fatal','--top-module','sb_pro_mixer_tb',
          '--Mdir','obj_dir','-CFLAGS','-std=c++20 -D_GLIBCXX_USE_CXX11_ABI=0',source,tb]
    assert run(args,'compile.log')==0,(folder/'compile.log').read_text()[-4000:]
    assert run(['C:/msys64/ucrt64/bin/mingw32-make.exe','-C','obj_dir','-f','Vsb_pro_mixer_tb.mk','-j2'],'build.log')==0,(folder/'build.log').read_text()[-4000:]
    code=run([folder/'obj_dir/Vsb_pro_mixer_tb.exe'],'simulation.log')
    remove_compiler_cache(folder)
    return code,(folder/'simulation.log').read_text()
code,log=simulate(out/'reference',rtl)
assert code==0 and 'PASS PRO MIXER REGISTERS' in log,log[-4000:]
summary=next(x for x in log.splitlines() if x.startswith('PASS PRO MIXER'))
result=dict(result='pass',summary=summary,source_hashes={x.relative_to(ROOT).as_posix():sha(x) for x in (rtl,tb,Path(__file__).resolve())},
    hardware_test=False,compared_with_real_card=False,negative_controls={})
print(summary,flush=True)
if a.negative_controls:
    text=rtl.read_text()
    for name,(old,new,expected) in CONTROLS.items():
        assert text.count(old)==1,name
        folder=out/('negative-'+name);folder.mkdir()
        mutant=folder/'sb_pro_mixer.sv';mutant.write_text(text.replace(old,new))
        code,log=simulate(folder/'run',mutant)
        assert code!=0 and expected in log,(name,log[-2000:])
        result['negative_controls'][name]=dict(result='rejected',failed_check=expected,mutant_sha256=sha(mutant))
        print('REJECTED',name+':',expected,flush=True)
(out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
