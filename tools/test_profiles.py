#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare both DSP implementations through one reset-applied menu selector."""
import argparse,hashlib,json,os,shutil,subprocess
from pathlib import Path
from firmware_identity import load_hex
from build_cleanup import remove_compiler_cache
ROOT=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--output',type=Path,required=True)
p.add_argument('--creative',type=Path,required=True)
p.add_argument('--anchor',type=Path,default=ROOT/'reference/snark-barker/firmware/sb.hex')
p.add_argument('--generated',type=Path,default=ROOT/'build/mcu-deps')
p.add_argument('--negative-controls',action='store_true')
a=p.parse_args();out=a.output.resolve()
assert out.is_relative_to(ROOT/'build');out.mkdir(parents=True,exist_ok=False)
env=os.environ.copy();env['PATH']='C:/msys64/ucrt64/bin;C:/msys64/usr/bin;'+env['PATH']
env['VERILATOR_ROOT']=(ROOT/'work/toolchain/ucrt64/share/verilator').as_posix()
temp=out/'tmp';temp.mkdir();env.update(TEMP=str(temp),TMP=str(temp),TMPDIR=str(temp))
sha=lambda x:hashlib.sha256(x.read_bytes()).hexdigest()
ref=ROOT/'reference/jtcores'
manifest=json.loads((a.generated/'manifest.json').read_text())
for name,expected in manifest['sources'].items():assert sha(ref/name)==expected,name
core=sorted((ref/'modules/jt8051/hdl').glob('*.v'));assert len(core)==6
authored=[ROOT/x for x in ('rtl/sb_profiles.sv','rtl/sb_dsp.sv','rtl/mcu/sb_mcu.sv',
    'rtl/mcu/sb_mcu_bridge.sv','rtl/mcu/sb_mcu_iram.sv')]
roms={name:load_hex(path) for name,path in [('creative',a.creative),('anchor',a.anchor)]}

def simulate(label,top,clock=50000000,mutant=None,expected_error=None):
    folder=out/label;folder.mkdir()
    if top=='sb_profiles_tb':
        sources=core+authored+[ROOT/'tests/sb_profiles_tb.sv']
        for name,expected in manifest['generated'].items():
            assert sha(a.generated/name)==expected
            shutil.copy2(a.generated/name,folder/name)
        for name,image in roms.items():
            (folder/f'{name}.mem').write_text(''.join(f'{image.get(i,255):02x}\n' for i in range(4096)))
    else:sources=[ROOT/'rtl/mcu/sb_mcu_iram.sv',ROOT/'tests/sb_mcu_iram_tb.sv']
    if mutant:
        path,old,new=mutant
        content=path.read_text();assert content.count(old)==1
        altered=folder/('mutant_'+path.name);altered.write_text(content.replace(old,new))
        sources[sources.index(path)]=altered
    def run(command,log):
        with (folder/log).open('w') as f:
            code=subprocess.run([str(x) for x in command],cwd=folder,env=env,
                stdout=f,stderr=subprocess.STDOUT).returncode
        return code
    command=[ROOT/'work/toolchain/ucrt64/bin/verilator_bin.exe','--cc','--exe','--main',
        '--timing','--assert','-DSIMULATION','-Wno-fatal','--top-module',top,
        '--Mdir','obj_dir','-I'+folder.as_posix(),'-CFLAGS','-std=c++20 -D_GLIBCXX_USE_CXX11_ABI=0']
    if top=='sb_profiles_tb':command+=[f'-GCLOCK_HZ={clock}']
    assert run(command+sources,'compile.log')==0,(folder/'compile.log').read_text()[-5000:]
    assert run(['C:/msys64/ucrt64/bin/mingw32-make.exe','-C','obj_dir','-f',f'V{top}.mk','-j2'],'build.log')==0,(folder/'build.log').read_text()[-5000:]
    code=run([folder/f'obj_dir/V{top}.exe'],'simulation.log')
    log=(folder/'simulation.log').read_text()
    if expected_error:
        assert code!=0 and expected_error in log,log[-5000:]
        summary=f'REJECTED {label}: {expected_error}'
    else:
        assert code==0 and 'PASS ' in log,log[-5000:]
        summary=next(x for x in log.splitlines() if x.startswith('PASS '))
    print(summary,flush=True)
    remove_compiler_cache(folder)
    return dict(name=label,result='negative-rejected' if expected_error else 'pass',summary=summary,clock_hz=clock)

results=[simulate('profiles-50','sb_profiles_tb'),simulate('profiles-28','sb_profiles_tb',28125000),
    simulate('iram','sb_mcu_iram_tb')]
if a.negative_controls:
    results+=[simulate('negative-live-rom','sb_profiles_tb',mutant=(authored[0],
        'assign rom_profile=active_profile==1;','assign rom_profile=requested_profile==1;'),
        expected_error='ROM bank never switches during DMA')]
    results+=[simulate('negative-incomplete-clear','sb_mcu_iram_tb',mutant=(authored[4],
        'wire port_write=clearing ||','wire port_write=(clearing && clear_address==0) ||'),
        expected_error='cold restart removes previous firmware state')]
files=core+authored+[ROOT/x for x in ('tests/sb_profiles_tb.sv','tests/sb_mcu_iram_tb.sv',
    'tools/test_profiles.py','tools/firmware_identity.py','tools/build_cleanup.py','config/dsp-menu.json')]
(out/'result.json').write_text(json.dumps(dict(result='pass',tests=results,
    sources={x.relative_to(ROOT).as_posix():sha(x) for x in files},
    firmware_file_hashes=dict(creative=sha(a.creative),anchor=sha(a.anchor)),
    firmware_included_in_release=False,physical_test=False,menu_integrated_in_fpgaMach=False),indent=2)+'\n')
