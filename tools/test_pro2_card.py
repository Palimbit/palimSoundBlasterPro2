#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Whole Sound Blaster Pro 2 composition; local ROM, never packaged."""
import argparse, hashlib, json, os, shutil, subprocess, sys, zlib
from pathlib import Path
from firmware_identity import load_hex
from build_cleanup import remove_compiler_cache
ROOT=Path(__file__).resolve().parents[1]
PIN='f64dbe2fd4a93df954d74248bf65b4abe8d97a57'
# (file, old, new, check that must fail)
CONTROLS={
    'voice-unmuted':(ROOT/'rtl/card/sb_pro2_card.sv',".voice_mute(dac_mute || store_reset),",".voice_mute(store_reset),",'speaker off'),
    'no-master':(ROOT/'rtl/card/sb_pro2_audio.sv',"scale(limit17(sum_l),gain(master_volume[5:3]))","scale(limit17(sum_l),17'd32768)",'master 6'),
    'linear-levels':(ROOT/'rtl/card/sb_pro2_audio.sv',"3'd4:gain=17'd8231;","3'd4:gain=17'd18725;",'master 4'),
    'mono-voice':(ROOT/'rtl/card/sb_pro2_card.sv',".left(voice_left),.right(voice_right),.right_selected());",".left(voice_left),.right(),.right_selected());\n    assign voice_right=voice_left;",'stereo frame 0'),
    'fm-one-side':(ROOT/'rtl/card/sb_pro2_card.sv',".fm_left(fm_pcm),.fm_right(fm_pcm),",".fm_left(fm_pcm),.fm_right(16'sd0),",'FM on both sides at full level'),
    'fm-a1-decoded':(ROOT/'rtl/opl/sb_pro_opl2.sv',"if(io_selected && !a0)io_rdata=status;","if(io_selected && !a0 && !io_addr[1])io_rdata=status;",'FM status at 38Ah'),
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
# JTOPL2 is bundled unmodified in rtl/jtopl; check it against its record.
spec=json.loads((ROOT/'config/jtopl2-dependency.json').read_text())
stage=[ROOT/x for x in spec['files'] if x.endswith('.v')]
for name,expected in spec['files'].items():
    assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==expected,name
image=load_hex(a.firmware);data=bytes(image.get(i,255) for i in range(4096))
program=''.join(f'{b:02x}\n' for b in data);crc=f'+CRC={zlib.crc32(data):08x}'
authored=[ROOT/x for x in ('rtl/mcu/sb_firmware_store.sv','rtl/mcu/sb_mcu_iram.sv','rtl/card/sb_card_mcu.sv',
    'rtl/card/sb_card_bridge.sv','rtl/card/sb_pro_mixer.sv','rtl/card/sb_pro_stereo.sv','rtl/card/sb_gameport.sv',
    'rtl/opl/sb_pro_opl2.sv','rtl/card/sb_pro2_audio.sv',
    'rtl/card/sb_pro2_card.sv','tests/sb_pro2_card_tb.sv')]
exe=ROOT/'work/toolchain/ucrt64/bin/verilator_bin.exe'
sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
def simulate(folder,replace=None):
    folder.mkdir(parents=True);temp=folder/'tmp';temp.mkdir()
    e=dict(env,TEMP=str(temp),TMP=str(temp),TMPDIR=str(temp))
    for name,expected in manifest['generated'].items():
        shutil.copy2(a.generated/name,folder/name);assert sha(folder/name)==expected
    (folder/'program.mem').write_text(program)
    def run(command,log):
        with (folder/log).open('w') as f:
            return subprocess.run([str(x) for x in command],cwd=folder,env=e,stdout=f,stderr=subprocess.STDOUT).returncode
    sources=stage+core+[replace[1] if replace and x==replace[0] else x for x in authored]
    args=[exe,'--cc','--exe','--main','--timing','--assert','-DSIMULATION','-Wno-fatal',
          '--top-module','sb_pro2_card_tb','--Mdir','obj_dir','-I'+folder.as_posix(),
          '-CFLAGS','-std=c++20 -D_GLIBCXX_USE_CXX11_ABI=0',f'-GCLOCK_HZ={a.clock}']+sources
    assert run(args,'compile.log')==0,(folder/'compile.log').read_text()[-6000:]
    assert run(['C:/msys64/ucrt64/bin/mingw32-make.exe','-C','obj_dir','-f','Vsb_pro2_card_tb.mk','-j2'],'build.log')==0,(folder/'build.log').read_text()[-6000:]
    code=run([folder/'obj_dir/Vsb_pro2_card_tb.exe',crc],'simulation.log')
    remove_compiler_cache(folder)
    return code,(folder/'simulation.log').read_text()
code,log=simulate(out/'reference')
assert code==0 and 'PASS PRO2 CARD' in log,log[-5000:]
summary=next(x for x in log.splitlines() if x.startswith('PASS PRO2 CARD'))
result=dict(result='pass',summary=summary,jt8051_commit=PIN,jtopl_commit=spec['commit'],clock_hz=a.clock,
    firmware=dict(file_sha256=sha(a.firmware),crc32=f'{zlib.crc32(data):08x}',published=False),
    source_hashes={x.relative_to(ROOT).as_posix():sha(x) for x in authored+[Path(__file__).resolve()]},
    hardware_test=False,compared_with_real_card=False,negative_controls={})
print(summary,flush=True)
if a.negative_controls:
    for name,(path,old,new,expected) in CONTROLS.items():
        text=path.read_text();assert text.count(old)==1,name
        folder=out/('negative-'+name);folder.mkdir()
        mutant=folder/path.name;mutant.write_text(text.replace(old,new))
        code,log=simulate(folder/'run',(path,mutant))
        assert code!=0 and expected in log,(name,log[-2500:])
        result['negative_controls'][name]=dict(result='rejected',failed_check=expected,mutant_sha256=sha(mutant))
        print('REJECTED',name+':',expected,flush=True)
(out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
