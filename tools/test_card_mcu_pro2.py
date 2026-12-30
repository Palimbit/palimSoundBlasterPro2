#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Card MCU and duplex bridge with the Pro 2 wiring; local ROM, never packaged."""
import argparse, hashlib, json, os, shutil, subprocess
from pathlib import Path
from firmware_identity import load_hex
from build_cleanup import remove_compiler_cache
ROOT=Path(__file__).resolve().parents[1]
PIN='f64dbe2fd4a93df954d74248bf65b4abe8d97a57'
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--output',type=Path,required=True)
p.add_argument('--firmware',type=Path,required=True,help='DSP 3.02 image, Intel HEX')
p.add_argument('--clock',type=int,default=50000000)
p.add_argument('--generated',type=Path,default=ROOT/'build/mcu-packed')
p.add_argument('--negative-control',choices=['wiring20'],
    help='wiring20: the same firmware on the Sound Blaster 2.0 port wiring')
a=p.parse_args();out=a.output.resolve()
assert out.is_relative_to(ROOT/'build');out.mkdir(parents=True,exist_ok=False)
env=os.environ.copy();env['PATH']='C:/msys64/ucrt64/bin;C:/msys64/usr/bin;'+env['PATH']
env['VERILATOR_ROOT']=(ROOT/'work/toolchain/ucrt64/share/verilator').as_posix()
temp=out/'tmp';temp.mkdir();env.update(TEMP=str(temp),TMP=str(temp),TMPDIR=str(temp))
ref=ROOT/'reference/jtcores'
git=lambda *args:subprocess.check_output(['git','-c',f'safe.directory={ref.as_posix()}',
    '-C',ref,*args],text=True).strip()
assert git('rev-parse','HEAD')==PIN
sources=sorted((ref/'modules/jt8051/hdl').glob('*.v'))
assert len(sources)==6
manifest=json.loads((a.generated/'manifest.json').read_text())
for name in manifest['generated']:
    shutil.copy2(a.generated/name,out/name)
assert manifest['commit']==PIN
for name,expected in manifest['generated'].items():
    assert hashlib.sha256((out/name).read_bytes()).hexdigest()==expected
image=load_hex(a.firmware)
(out/'program.mem').write_text(''.join(f'{image.get(i,255):02x}\n' for i in range(4096)))
authored=[ROOT/'rtl/card/sb_card_mcu.sv',ROOT/'rtl/card/sb_card_bridge.sv',
    ROOT/'rtl/mcu/sb_mcu_iram.sv',ROOT/'tests/sb_card_mcu_pro2_tb.sv']
sources+=authored
def run(command,log):
    with (out/log).open('w') as f:
        result=subprocess.run([str(x) for x in command],cwd=out,env=env,stdout=f,stderr=subprocess.STDOUT)
    return result.returncode
exe=ROOT/'work/toolchain/ucrt64/bin/verilator_bin.exe'
pro2=0 if a.negative_control else 1
args=[exe,'--cc','--exe','--main','--timing','--assert','-DSIMULATION','-Wno-fatal',
      '--top-module','sb_card_mcu_pro2_tb','--Mdir','obj_dir','-I'+out.as_posix(),
      '-CFLAGS','-std=c++20 -D_GLIBCXX_USE_CXX11_ABI=0',
      f'-GCLOCK_HZ={a.clock}',f'-GPRO2={pro2}']+sources
assert run(args,'compile.log')==0,(out/'compile.log').read_text()[-6000:]
assert run(['C:/msys64/ucrt64/bin/mingw32-make.exe','-C','obj_dir','-f','Vsb_card_mcu_pro2_tb.mk','-j2'],'build.log')==0,(out/'build.log').read_text()[-6000:]
code=run([out/'obj_dir/Vsb_card_mcu_pro2_tb.exe'],'simulation.log')
log=(out/'simulation.log').read_text()
if a.negative_control:
    expected='direct sample returns the converter value'
    assert code!=0 and expected in log,log[-4000:]
    summary='REJECTED CARD MCU PRO2 '+a.negative_control+': '+expected
else:
    assert code==0 and 'PASS CARD MCU PRO2' in log,log[-5000:]
    summary=next(x for x in log.splitlines() if x.startswith('PASS CARD MCU PRO2'))
sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
result=dict(result='negative-rejected' if a.negative_control else 'pass',summary=summary,
    core_commit=PIN,core_license='GPL-3.0-or-later',clock_hz=a.clock,
    firmware=dict(file_sha256=sha(a.firmware),published=False),
    source_hashes={x.relative_to(ROOT).as_posix():sha(x) for x in
        sources+[Path(__file__).resolve(),ROOT/'tools/firmware_identity.py',ROOT/'tools/build_cleanup.py'] if x.is_relative_to(ROOT)},
    generated_hashes={x:sha(out/x) for x in manifest['generated']},
    hardware_test=False,cycle_fidelity_validated_against_silicon=False)
(out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
print(summary,flush=True)
remove_compiler_cache(out)
