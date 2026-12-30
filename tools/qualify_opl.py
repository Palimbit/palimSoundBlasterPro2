#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Qualify ISA waits and real existing OPL2, consuming external files read-only."""
import argparse,csv,json,math,os,shutil,statistics,subprocess
from pathlib import Path
from qualify_card import ROOT,sha,require
from firmware_identity import load_hex
from build_cleanup import remove_compiler_cache
from opl_context import inspect_context

def analyze(path,clock):
    with path.open(newline='') as f:rows=list(csv.DictReader(f))
    values=[int(r['pcm']) for r in rows];cycles=[int(r['cycle']) for r in rows]
    require(len(values)==4096,'captured 4096 samples')
    floor=(clock*72)//3579545;require(set(b-a for a,b in zip(cycles,cycles[1:]))<={floor,floor+1},'audio cadence')
    require(min(values)<-1000 and max(values)>1000,'signed FM tone')
    mean=statistics.mean(values);centered=[x-mean for x in values]
    rate=3579545/72
    def energy(hz):
        re=im=0.0
        for i,x in enumerate(centered):
            angle=2*math.pi*hz*i/rate;window=.5-.5*math.cos(2*math.pi*i/(len(values)-1))
            re+=x*window*math.cos(angle);im+=x*window*math.sin(angle)
        return re*re+im*im
    peak=max(range(430,451),key=energy);require(abs(peak-440)<=2,'approximately 440Hz actual synthesis')
    return dict(samples=len(values),minimum=min(values),maximum=max(values),spectral_peak_hz=peak,
        sample_rate_hz=rate,cycle_intervals=sorted(set(b-a for a,b in zip(cycles,cycles[1:]))))

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--stage',type=Path);p.add_argument('--creative',type=Path,required=True)
    p.add_argument('--anchor',type=Path,default=ROOT/'reference/snark-barker/firmware/sb.hex')
    p.add_argument('--clocks',type=int,nargs='+',default=[50000000,28125000]);p.add_argument('--negative-controls',action='store_true')
    p.add_argument('--bus-only',action='store_true');a=p.parse_args()
    out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'output under build');out.mkdir(parents=True,exist_ok=False)
    external,context=inspect_context(a.stage)
    deps=ROOT/'build/mcu-deps';manifest=json.loads((deps/'manifest.json').read_text());ref=ROOT/'reference/jtcores'
    for rel,digest in manifest['sources'].items():require(sha(ref/rel)==digest,'JT8051 '+rel)
    for name,digest in manifest['generated'].items():require(sha(deps/name)==digest,'generated '+name)
    cms=json.loads((ROOT/'docs/cms-dependency.json').read_text())
    for name,digest in cms['files'].items():require(sha(ROOT/'reference/saa1099'/name)==digest,'CMS '+name)
    authored=sorted((ROOT/'rtl/opl').glob('*.sv'))
    base=sorted((ref/'modules/jt8051/hdl').glob('*.v'))+sorted((ROOT/'rtl/card').glob('*.sv'))+[
        ROOT/'reference/saa1099/saa1099.sv',ROOT/'rtl/mcu/sb_mcu_iram.sv',ROOT/'rtl/sb_dsp.sv']
    peripheral_tb=ROOT/'tests/sb_opl_peripherals_tb.sv'
    bus=[ROOT/'rtl/opl/sb_isa_wait_adapter.sv',ROOT/'rtl/opl/sb_opl_request_bridge.sv',ROOT/'tests/sb_opl_bus_tb.sv']
    audio=external+base+authored+[ROOT/'tests/sb_opl_audio_tb.sv']
    tracked=base+authored+bus+[peripheral_tb,ROOT/'tests/sb_opl_audio_tb.sv',Path(__file__),ROOT/'tools/opl_context.py',ROOT/'tools/build_cleanup.py',ROOT/'tools/firmware_identity.py']
    before={x.relative_to(ROOT).as_posix():sha(x) for x in tracked}
    env=os.environ.copy();env['PATH']='C:/msys64/ucrt64/bin;C:/msys64/usr/bin;'+env['PATH']
    env['VERILATOR_ROOT']=(ROOT/'work/toolchain/ucrt64/share/verilator').as_posix()
    def run(command,folder,log,expected=None):
        with (folder/log).open('w') as stream:code=subprocess.run([str(x) for x in command],cwd=folder,env=env,stdout=stream,stderr=subprocess.STDOUT).returncode
        text=(folder/log).read_text();require((code!=0 and expected in text) if expected else code==0,text[-7000:]);return text
    def compile_test(label,top,sources,clock=None,mutation=None):
        folder=out/label;folder.mkdir();(folder/'tmp').mkdir();env.update(TEMP=str(folder/'tmp'),TMP=str(folder/'tmp'),TMPDIR=str(folder/'tmp'))
        for name in manifest['generated']:shutil.copy2(deps/name,folder/name)
        selected=list(sources)
        if mutation:
            source,old,new=mutation;data=source.read_text(encoding='utf-8');require(data.count(old)==1,'mutation site')
            local=folder/source.name;local.write_text(data.replace(old,new),encoding='utf-8');selected[selected.index(source)]=local
        command=[ROOT/'work/toolchain/ucrt64/bin/verilator_bin.exe','--cc','--exe','--main','--timing','--assert','-DSIMULATION','-Wno-fatal',
            '--top-module',top,'--Mdir','obj_dir','-I'+folder.as_posix(),'-CFLAGS','-std=c++20 -D_GLIBCXX_USE_CXX11_ABI=0']
        if clock:command+=[f'-GCLOCK_HZ={clock}']
        run(command+selected,folder,'compile.log')
        run(['C:/msys64/ucrt64/bin/mingw32-make.exe','-C','obj_dir','-f',f'V{top}.mk','-j2'],folder,'build.log');remove_compiler_cache(folder)
        return folder/'obj_dir'/f'V{top}.exe'
    def inputs(folder,rom):
        folder.mkdir();image=load_hex(rom)
        (folder/'program.mem').write_text(''.join(f'{image.get(i,255):02x}\n' for i in range(4096)))
        shutil.copy2(deps/'jt8051.uc',folder/'jt8051.uc')
    print('RUN OPL BUS',flush=True);exe=compile_test('bus','sb_opl_bus_tb',bus)
    log=run([exe],out/'bus','simulation.log');require('PASS OPL BUS' in log,'bus pass');print(log.split('PASS ')[-1].splitlines()[0],flush=True)
    negative=[];runs=[]
    if not a.bus_only:
        for clock in a.clocks:
            exe=compile_test('compile-'+str(clock),'sb_opl_audio_tb',audio,clock)
            for profile,minor,rom in [('creative',2,a.creative),('anchor',1,a.anchor)]:
                folder=out/f'{profile}-{clock}';inputs(folder,rom);print('RUN OPL AUDIO',profile,clock,flush=True)
                log=run([exe,f'+MINOR={minor}'],folder,'simulation.log');require('PASS OPL AUDIO' in log,'audio pass')
                runs.append(dict(profile=profile,clock_hz=clock,result='pass',firmware_file_sha256=sha(rom),trace_sha256=sha(folder/'trace.csv'),
                    analysis=analyze(folder/'trace.csv',clock),summary=next(x for x in log.splitlines() if x.startswith('PASS OPL AUDIO'))));print(runs[-1]['summary'],flush=True)
    peripherals=[]
    if not a.bus_only:
        selected=[x for x in audio if x!=ROOT/'tests/sb_opl_audio_tb.sv']+[peripheral_tb]
        exe=compile_test('compile-peripherals','sb_opl_peripherals_tb',selected,a.clocks[0])
        for profile,minor,rom in [('creative',2,a.creative),('anchor',1,a.anchor)]:
            folder=out/('peripherals-'+profile);inputs(folder,rom)
            log=run([exe,f'+MINOR={minor}'],folder,'simulation.log');require('PASS OPL PERIPHERALS' in log,'peripherals pass')
            peripherals.append(dict(profile=profile,clock_hz=a.clocks[0],result='pass',trace_sha256=sha(folder/'trace.csv'),
                firmware_file_sha256=sha(rom),summary=next(x for x in log.splitlines() if x.startswith('PASS OPL PERIPHERALS'))))
            print(peripherals[-1]['summary'],flush=True)
    if a.negative_controls:
        mutations=[('alias',ROOT/'rtl/opl/sb_opl_request_bridge.sv',"assign req_addr={19'h001c4,address_bit};","assign req_addr=20'h388;",'remapped request metadata held'),
            ('ready',ROOT/'rtl/opl/sb_isa_wait_adapter.sv','assign iochrdy=!reset_n ||','assign iochrdy=1\'b1 || !reset_n ||','OPL cycle waits before first response')]
        for name,source,old,new,message in mutations:
            exe=compile_test('negative-'+name,'sb_opl_bus_tb',bus,mutation=(source,old,new))
            run([exe],out/('negative-'+name),'simulation.log',message)
            negative.append(dict(name=name,result='rejected',assertion=message,mutant_sha256=sha(out/('negative-'+name)/source.name)))
        if not a.bus_only:
            source=ROOT/'rtl/opl/sb_card_opl_system.sv'
            # Silence the composition output, leaving the existing synth untouched.
            text=source.read_text();require(text.count('    cpu_pcs86_adlib_byte')==1,'silence assignment site')
            mutation=(source,'.pcm(opl_pcm),.pcm_valid(opl_pcm_valid));', '.pcm(),.pcm_valid(opl_pcm_valid));\n    assign opl_pcm=16\'sd0;')
            exe=compile_test('compile-negative-silence','sb_opl_audio_tb',audio,a.clocks[0],mutation)
            folder=out/'negative-silence';inputs(folder,a.creative)
            run([exe],folder,'simulation.log','existing OPL2 synthesizer produces actual PCM')
            negative.append(dict(name='silence',result='rejected',assertion='existing OPL2 synthesizer produces actual PCM',
                mutant_sha256=sha(out/'compile-negative-silence'/source.name)))
    require(before=={x.relative_to(ROOT).as_posix():sha(x) for x in tracked},'local source hashes')
    for name,digest in context['sources'].items():require(sha(name)==digest,'external read-only source unchanged')
    (out/'result.json').write_text(json.dumps(dict(result='pass',source_hashes=before,context=context,bus_only=a.bus_only,
        bus_summary=next(x for x in (out/'bus/simulation.log').read_text().splitlines() if x.startswith('PASS OPL BUS')),
        runs=runs,peripherals=peripherals,negative_controls=negative,board_test=False,external_sources_copied=False),indent=2)+'\n')
    print('PASS OPL QUALIFICATION',flush=True)
if __name__=='__main__':main()
