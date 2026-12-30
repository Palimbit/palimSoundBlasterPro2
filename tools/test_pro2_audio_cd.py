#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""CD input of the Sound Blaster Pro 2 output mix: simulation with negative controls."""
import argparse, hashlib, json, os, subprocess
from pathlib import Path
from build_cleanup import remove_compiler_cache
ROOT=Path(__file__).resolve().parents[1]
# Each mutation must make the suite fail at the named check.
CONTROLS={
    'cd-not-mixed':("wide_l=19'(voice_l)+19'(synth_l)+19'(disc_l)","wide_l=19'(voice_l)+19'(synth_l)",'CD 0/0'),
    'cd-at-fm-level':("disc_l<=scale(17'(cd_left),gain(cd_volume[5:3]))","disc_l<=scale(17'(cd_left),gain(fm_volume[5:3]))",'CD 0/0'),
    'cd-channels-swapped':("disc_l<=scale(17'(cd_left),","disc_l<=scale(17'(cd_right),",'CD 0/0'),
    'cd-right-at-left-level':("disc_r<=scale(17'(cd_right),gain(cd_volume[2:0]))","disc_r<=scale(17'(cd_right),gain(cd_volume[5:3]))",'CD 7/4'),
}
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--output',type=Path,required=True)
p.add_argument('--toolchain',type=Path,default=ROOT/'work/toolchain/ucrt64',help='folder with bin/verilator_bin.exe and share/verilator')
p.add_argument('--negative-controls',action='store_true')
a=p.parse_args();out=a.output.resolve()
assert out.is_relative_to(ROOT/'build');out.mkdir(parents=True,exist_ok=False)
env=os.environ.copy();env['PATH']='C:/msys64/ucrt64/bin;C:/msys64/usr/bin;'+env['PATH']
env['VERILATOR_ROOT']=(a.toolchain/'share/verilator').as_posix()
exe=a.toolchain/'bin/verilator_bin.exe'
rtl=ROOT/'rtl/card/sb_pro2_audio.sv';tb=ROOT/'tests/sb_pro2_audio_cd_tb.sv'
sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
def simulate(folder,source):
    folder.mkdir();temp=folder/'tmp';temp.mkdir()
    e=dict(env,TEMP=str(temp),TMP=str(temp),TMPDIR=str(temp))
    def run(command,log):
        with (folder/log).open('w') as f:
            return subprocess.run([str(x) for x in command],cwd=folder,env=e,stdout=f,stderr=subprocess.STDOUT).returncode
    args=[exe,'--cc','--exe','--main','--timing','--assert','-Wno-fatal','--top-module','sb_pro2_audio_cd_tb',
          '--Mdir','obj_dir','-CFLAGS','-std=c++20 -D_GLIBCXX_USE_CXX11_ABI=0',source,tb]
    assert run(args,'compile.log')==0,(folder/'compile.log').read_text()[-4000:]
    assert run(['C:/msys64/ucrt64/bin/mingw32-make.exe','-C','obj_dir','-f','Vsb_pro2_audio_cd_tb.mk','-j2'],'build.log')==0,(folder/'build.log').read_text()[-4000:]
    code=run([folder/'obj_dir/Vsb_pro2_audio_cd_tb.exe'],'simulation.log')
    remove_compiler_cache(folder)
    return code,(folder/'simulation.log').read_text()
code,log=simulate(out/'reference',rtl)
assert code==0 and 'PASS PRO2 AUDIO CD' in log,log[-4000:]
summary=next(x for x in log.splitlines() if x.startswith('PASS PRO2 AUDIO CD'))
result=dict(result='pass',summary=summary,source_hashes={x.relative_to(ROOT).as_posix():sha(x) for x in (rtl,tb,Path(__file__).resolve())},
    hardware_test=False,compared_with_real_card=False,negative_controls={})
print(summary,flush=True)
if a.negative_controls:
    text=rtl.read_text()
    for name,(old,new,expected) in CONTROLS.items():
        assert text.count(old)==1,name
        folder=out/('negative-'+name);folder.mkdir()
        mutant=folder/'sb_pro2_audio.sv';mutant.write_text(text.replace(old,new))
        code,log=simulate(folder/'run',mutant)
        assert code!=0 and expected in log,(name,log[-2000:])
        result['negative_controls'][name]=dict(result='rejected',failed_check=expected,mutant_sha256=sha(mutant))
        print('REJECTED',name+':',expected,flush=True)
(out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
