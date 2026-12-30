#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Local ROM evaluation, isolated JT8051 alternative; never packages ROM bytes."""
import argparse, hashlib, json, os, shutil, subprocess
from pathlib import Path
from firmware_identity import load_hex
from build_cleanup import remove_compiler_cache
ROOT=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--output',type=Path,required=True)
p.add_argument('--firmware',type=Path,required=True)
p.add_argument('--minor',type=int,required=True)
p.add_argument('--major',type=int,default=2)
p.add_argument('--clock',type=int,default=50000000)
p.add_argument('--generated',type=Path,default=ROOT/'build/mcu-deps')
p.add_argument('--negative-control',choices=['irq','movx-live'])
a=p.parse_args();out=a.output.resolve()
assert out.is_relative_to(ROOT/'build');out.mkdir(parents=True,exist_ok=False)
env=os.environ.copy();env['PATH']='C:/msys64/ucrt64/bin;C:/msys64/usr/bin;'+env['PATH']
env['VERILATOR_ROOT']=(ROOT/'work/toolchain/ucrt64/share/verilator').as_posix()
temp=out/'tmp';temp.mkdir();env.update(TEMP=str(temp),TMP=str(temp),TMPDIR=str(temp))
ref=ROOT/'reference/jtcores'
git=lambda *args:subprocess.check_output(['git','-c',f'safe.directory={ref.as_posix()}',
    '-C',ref,*args],text=True).strip()
assert git('rev-parse','HEAD')=='f64dbe2fd4a93df954d74248bf65b4abe8d97a57'
sources=sorted((ref/'modules/jt8051/hdl').glob('*.v'))
assert len(sources)==6
for source in sources:
    assert 'SPDX-License-Identifier: GPL-3.0-or-later' in source.read_text()[:200]
manifest=json.loads((a.generated/'manifest.json').read_text())
for name in manifest['generated']:
    shutil.copy2(a.generated/name,out/name)
assert manifest['commit']==git('rev-parse','HEAD')
for name,expected in manifest['generated'].items():
    assert hashlib.sha256((out/name).read_bytes()).hexdigest()==expected
image=load_hex(a.firmware)
(out/'program.mem').write_text(''.join(f'{image.get(i,255):02x}\n' for i in range(4096)))
authored=[ROOT/'rtl/mcu/sb_mcu.sv',ROOT/'rtl/mcu/sb_mcu_bridge.sv',ROOT/'tests/sb_mcu_tb.sv',ROOT/'rtl/mcu/sb_mcu_iram.sv']
sources+=authored
if a.negative_control:
    selected_source=authored[1] if a.negative_control=='irq' else authored[0]
    text=selected_source.read_text()
    old,new=(('if(rd && a_status)irq<=0;','if(rd && a_data)irq<=0;') if a.negative_control=='irq'
         else ('.x_din(xread_q)', '.x_din(ram_data)'))
    assert text.count(old)==1
    mutant=out/('mutant_'+selected_source.name);mutant.write_text(text.replace(old,new))
    sources[sources.index(selected_source)]=mutant
def run(command,log):
    with (out/log).open('w') as f:
        result=subprocess.run([str(x) for x in command],cwd=out,env=env,stdout=f,stderr=subprocess.STDOUT)
    return result.returncode
exe=ROOT/'work/toolchain/ucrt64/bin/verilator_bin.exe'
args=[exe,'--cc','--exe','--main','--timing','--assert','-DSIMULATION','-Wno-fatal',
      '--top-module','sb_mcu_tb','--Mdir','obj_dir','-I'+out.as_posix(),
      '-CFLAGS','-std=c++20 -D_GLIBCXX_USE_CXX11_ABI=0',
      f'-GCLOCK_HZ={a.clock}',f'-GMAJOR={a.major}',f'-GMINOR={a.minor}']+sources
assert run(args,'compile.log')==0,(out/'compile.log').read_text()[-6000:]
assert run(['C:/msys64/ucrt64/bin/mingw32-make.exe','-C','obj_dir','-f','Vsb_mcu_tb.mk','-j2'],'build.log')==0,(out/'build.log').read_text()[-6000:]
code=run([out/'obj_dir/Vsb_mcu_tb.exe'],'simulation.log')
log=(out/'simulation.log').read_text()
if a.negative_control:
    expected='IRQ read acknowledgement' if a.negative_control=='irq' else 'response got e8 expected 5a'
    assert code!=0 and expected in log,log[-4000:]
    summary='REJECTED MCU '+a.negative_control+': '+expected
else:
    assert code==0 and 'PASS MCU' in log,log[-5000:]
    summary=next(x for x in log.splitlines() if x.startswith('PASS MCU'))
sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
result=dict(result='negative-rejected' if a.negative_control else 'pass',summary=summary,
    core_commit=git('rev-parse','HEAD'),core_license='GPL-3.0-or-later',clock_hz=a.clock,
    firmware=dict(file_sha256=sha(a.firmware),version_observed=f'{a.major}.{a.minor}',published=False),
    source_hashes={x.relative_to(ROOT).as_posix():sha(x) for x in
        sources+[Path(__file__).resolve(),ROOT/'tools/firmware_identity.py',ROOT/'tools/build_cleanup.py'] if x.is_relative_to(ROOT)},
    generated_hashes={x:sha(out/x) for x in manifest['generated']},
    hardware_test=False,cycle_fidelity_validated_against_silicon=False)
(out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
print(summary,flush=True)
remove_compiler_cache(out)
