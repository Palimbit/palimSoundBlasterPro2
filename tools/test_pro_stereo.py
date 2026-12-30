#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pro 2 stereo switch with the card MCU and mixer; local ROM, never packaged."""
import argparse, hashlib, json, os, shutil, subprocess
from pathlib import Path
from firmware_identity import load_hex
from build_cleanup import remove_compiler_cache
ROOT=Path(__file__).resolve().parents[1]
PIN='f64dbe2fd4a93df954d74248bf65b4abe8d97a57'
SWITCH=ROOT/'rtl/card/sb_pro_stereo.sv'
# Each mutation of the switch must make the suite fail at the named check.
CONTROLS={
    'no-restart':("end else if(restart || !stereo)begin","end else if(!stereo)begin",'filter write restarts the switch'),
    'no-settle':("wire take=settle==1 || dac_raw!=dac_old;","wire take=dac_raw!=dac_old;",'equal byte reaches its channel'),
    'no-advance':("if(started)right_selected<=!right_selected;","",'R0 on the right, left holds'),
    'wrong-first':("started<=0;right_selected<=!first_left;","started<=0;right_selected<=first_left;",'silent byte went to the left channel'),
}
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--output',type=Path,required=True)
p.add_argument('--firmware',type=Path,required=True,help='DSP 3.02 image, Intel HEX')
p.add_argument('--clock',type=int,default=50000000)
p.add_argument('--generated',type=Path,default=ROOT/'build/mcu-packed')
p.add_argument('--negative-controls',action='store_true')
a=p.parse_args();out=a.output.resolve()
assert out.is_relative_to(ROOT/'build');out.mkdir(parents=True,exist_ok=False)
env=os.environ.copy();env['PATH']='C:/msys64/ucrt64/bin;C:/msys64/usr/bin;'+env['PATH']
env['VERILATOR_ROOT']=(ROOT/'work/toolchain/ucrt64/share/verilator').as_posix()
ref=ROOT/'reference/jtcores'
head=subprocess.check_output(['git','-c',f'safe.directory={ref.as_posix()}','-C',ref,'rev-parse','HEAD'],text=True).strip()
assert head==PIN
core=sorted((ref/'modules/jt8051/hdl').glob('*.v'));assert len(core)==6
manifest=json.loads((a.generated/'manifest.json').read_text());assert manifest['commit']==PIN
image=load_hex(a.firmware)
program=''.join(f'{image.get(i,255):02x}\n' for i in range(4096))
authored=[ROOT/'rtl/card/sb_card_mcu.sv',ROOT/'rtl/card/sb_card_bridge.sv',ROOT/'rtl/mcu/sb_mcu_iram.sv',
    ROOT/'rtl/card/sb_pro_mixer.sv',SWITCH,ROOT/'tests/sb_pro_stereo_tb.sv']
exe=ROOT/'work/toolchain/ucrt64/bin/verilator_bin.exe'
sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
def simulate(folder,switch):
    folder.mkdir(parents=True);temp=folder/'tmp';temp.mkdir()
    e=dict(env,TEMP=str(temp),TMP=str(temp),TMPDIR=str(temp))
    for name,expected in manifest['generated'].items():
        shutil.copy2(a.generated/name,folder/name)
        assert sha(folder/name)==expected
    (folder/'program.mem').write_text(program)
    def run(command,log):
        with (folder/log).open('w') as f:
            return subprocess.run([str(x) for x in command],cwd=folder,env=e,stdout=f,stderr=subprocess.STDOUT).returncode
    sources=core+[switch if x==SWITCH else x for x in authored]
    args=[exe,'--cc','--exe','--main','--timing','--assert','-DSIMULATION','-Wno-fatal',
          '--top-module','sb_pro_stereo_tb','--Mdir','obj_dir','-I'+folder.as_posix(),
          '-CFLAGS','-std=c++20 -D_GLIBCXX_USE_CXX11_ABI=0',f'-GCLOCK_HZ={a.clock}']+sources
    assert run(args,'compile.log')==0,(folder/'compile.log').read_text()[-6000:]
    assert run(['C:/msys64/ucrt64/bin/mingw32-make.exe','-C','obj_dir','-f','Vsb_pro_stereo_tb.mk','-j2'],'build.log')==0,(folder/'build.log').read_text()[-6000:]
    code=run([folder/'obj_dir/Vsb_pro_stereo_tb.exe'],'simulation.log')
    remove_compiler_cache(folder)
    return code,(folder/'simulation.log').read_text()
code,log=simulate(out/'reference',SWITCH)
assert code==0 and 'PASS PRO STEREO' in log,log[-5000:]
summary=next(x for x in log.splitlines() if x.startswith('PASS PRO STEREO'))
result=dict(result='pass',summary=summary,core_commit=PIN,core_license='GPL-3.0-or-later',clock_hz=a.clock,
    firmware=dict(file_sha256=sha(a.firmware),published=False),
    source_hashes={x.relative_to(ROOT).as_posix():sha(x) for x in authored+[Path(__file__).resolve()]},
    hardware_test=False,compared_with_real_card=False,negative_controls={})
print(summary,flush=True)
if a.negative_controls:
    text=SWITCH.read_text()
    for name,(old,new,expected) in CONTROLS.items():
        assert text.count(old)==1,name
        folder=out/('negative-'+name);folder.mkdir()
        mutant=folder/'sb_pro_stereo.sv';mutant.write_text(text.replace(old,new))
        code,log=simulate(folder/'run',mutant)
        assert code!=0 and expected in log,(name,log[-2500:])
        result['negative_controls'][name]=dict(result='rejected',failed_check=expected,mutant_sha256=sha(mutant))
        print('REJECTED',name+':',expected,flush=True)
(out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
