#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Qualify DSP DMA length boundaries, rate requests, IRQ race, and tiny ADPCM."""
import argparse,csv,hashlib,json,os,shutil,statistics,subprocess
from collections import defaultdict
from pathlib import Path
from qualify_fidelity import ROOT,sha,require
from firmware_identity import load_hex
from build_cleanup import remove_compiler_cache

def make_cases(quick=False):
    cases=[]
    def add(label,command,length,tc,delay_index=-1,delay_us=0,irq_race=0):
        cases.append(dict(id=len(cases),label=label,command=command,length=length,time_constant=tc,
                          delay_index=delay_index,delay_us=delay_us,irq_race=irq_race))
    for length in (1,2,255,256,257,65536):add(f'pcm-length-{length}',0x14,length,211)
    for length in (1,255,256,257,65536):add(f'fast-length-{length}',0x91,length,233)
    for tc in (56,131,156,211):add(f'pcm-rate-tc-{tc}',0x14,16,tc)
    for tc in (211,233):add(f'fast-rate-tc-{tc}',0x91,16,tc)
    add('pcm-late-500us',0x14,32,156,15,500)
    add('fast-late-80us',0x91,16,233,7,80)
    add('irq-arrival-with-status-read',0x14,1,156,irq_race=1)
    for label,command in (('4bit',0x75),('2.6bit',0x77),('2bit',0x17)):
        for length in (1,2):add(f'{label}-reference-length-{length}',command,length,156)
    return [c for c in cases if not quick or c['length']<65536]

def stimulus(cases,path):
    keys=('id','command','length','time_constant','delay_index','delay_us','irq_race')
    path.write_text(str(len(cases))+'\n'+''.join(' '.join(str(c[k]) for k in keys)+'\n' for c in cases))

def pcm_byte(index):return ((index*73+(index>>8)*11)^0x5a)&255

def analyze(path,cases):
    expected={c['id']:c for c in cases};events=defaultdict(lambda:defaultdict(list))
    with path.open(newline='') as stream:
        for r in csv.DictReader(stream):
            case=int(r['case']);event=r['event']
            events[case][event].append((int(r['value']),int(r['oscillator'])))
    results=[]
    for c in cases:
        ev=events[c['id']];data=[x[0] for x in ev['dac']];acks=[x[0] for x in ev['ack']]
        require(len(acks)==c['length'],'DMA length in released trace')
        if c['command'] in (0x14,0x91):
            target=[pcm_byte(i) for i in range(c['length'])]
            require(data==target and acks==target,'PCM full sequence including word crossings')
        else:
            factor={0x75:2,0x77:3,0x17:4}[c['command']]
            require(len(data)==1+(c['length']-1)*factor and data[0]==128,'tiny ADPCM reference/count')
            require(acks==[128]+[0x12]*(c['length']-1),'tiny ADPCM input bytes')
        require(len(ev['end'])==1 and ev['end'][0][0]==len(data),'completion count in trace')
        require([x[0] for x in ev['irq']]==[1,0],'one IRQ assertion and acknowledgement')
        if c['irq_race']:require(len(ev['irq_race'])==1,'exact collision exercised')
        intervals=[b[1]-a[1] for a,b in zip(ev['dac'],ev['dac'][1:])]
        results.append(dict(**c,pcm_or_count='pass',dma_bytes=len(acks),dac_samples=len(data),
            dac_sha256=hashlib.sha256(bytes(data)).hexdigest(),dma_sha256=hashlib.sha256(bytes(acks)).hexdigest(),
            oscillator_intervals=None if not intervals else dict(min=min(intervals),max=max(intervals),
                median=statistics.median(intervals)),rate_is_simulated=True))
    return results

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True);p.add_argument('--creative',type=Path,required=True)
    p.add_argument('--anchor',type=Path,default=ROOT/'reference/snark-barker/firmware/sb.hex')
    p.add_argument('--clocks',nargs='+',type=int,default=[50000000,28125000])
    p.add_argument('--quick',action='store_true');p.add_argument('--negative-controls',action='store_true')
    a=p.parse_args();out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'output under build')
    out.mkdir(parents=True,exist_ok=False);cases=make_cases(a.quick)
    (out/'cases.json').write_text(json.dumps(cases,indent=2)+'\n')
    env=os.environ.copy();env['PATH']='C:/msys64/ucrt64/bin;C:/msys64/usr/bin;'+env['PATH']
    env['VERILATOR_ROOT']=(ROOT/'work/toolchain/ucrt64/share/verilator').as_posix()
    generated=ROOT/'build/mcu-deps';ref=ROOT/'reference/jtcores'
    manifest=json.loads((generated/'manifest.json').read_text())
    git=lambda *args:subprocess.check_output(['git','-c',f'safe.directory={ref.as_posix()}',
        '-C',str(ref),*args],text=True).strip()
    require(git('rev-parse','HEAD')=='f64dbe2fd4a93df954d74248bf65b4abe8d97a57','JT8051 pin')
    for rel,digest in manifest['sources'].items():require(sha(ref/rel)==digest,'upstream '+rel)
    for name,digest in manifest['generated'].items():require(sha(generated/name)==digest,'generated '+name)
    sources=sorted((ref/'modules/jt8051/hdl').glob('*.v'))+[
        ROOT/'rtl/mcu/sb_mcu.sv',ROOT/'rtl/mcu/sb_mcu_bridge.sv',ROOT/'rtl/mcu/sb_mcu_iram.sv',ROOT/'tests/sb_limits_tb.sv']
    tracked=sources+[Path(__file__),ROOT/'tools/qualify_fidelity.py',ROOT/'tools/firmware_identity.py',ROOT/'tools/build_cleanup.py']
    before={x.relative_to(ROOT).as_posix():sha(x) for x in tracked}
    def run(command,folder,log,expected=None):
        with (folder/log).open('w') as stream:
            code=subprocess.run([str(x) for x in command],cwd=folder,env=env,
                stdout=stream,stderr=subprocess.STDOUT).returncode
        text=(folder/log).read_text()
        if expected:require(code!=0 and expected in text,text[-6000:])
        else:require(code==0,text[-6000:])
    def compile_case(clock,label,mutant=False):
        folder=out/label;folder.mkdir();(folder/'tmp').mkdir()
        env.update(TEMP=str(folder/'tmp'),TMP=str(folder/'tmp'),TMPDIR=str(folder/'tmp'))
        for name in manifest['generated']:shutil.copy2(generated/name,folder/name)
        selected=list(sources)
        if mutant:
            bridge=ROOT/'rtl/mcu/sb_mcu_bridge.sv';text=bridge.read_text()
            old='if(rd && a_status)irq<=0;\n            if(!irequest_old && p3_out[2])irq<=1;'
            require(text.count(old)==1,'IRQ priority mutation site')
            local=folder/'mutant_sb_mcu_bridge.sv'
            local.write_text(text.replace(old,'if(!irequest_old && p3_out[2])irq<=1;\n            if(rd && a_status)irq<=0;'))
            selected[selected.index(bridge)]=local
        run([ROOT/'work/toolchain/ucrt64/bin/verilator_bin.exe','--cc','--exe','--main','--timing','--assert',
            '-DSIMULATION','-Wno-fatal','--top-module','sb_limits_tb','--Mdir','obj_dir','-I'+folder.as_posix(),
            '-CFLAGS','-std=c++20 -D_GLIBCXX_USE_CXX11_ABI=0',f'-GCLOCK_HZ={clock}']+selected,folder,'compile.log')
        run(['C:/msys64/ucrt64/bin/mingw32-make.exe','-C','obj_dir','-f','Vsb_limits_tb.mk','-j2'],folder,'build.log')
        remove_compiler_cache(folder);return folder/'obj_dir/Vsb_limits_tb.exe'
    def inputs(folder,rom):
        folder.mkdir();image=load_hex(rom)
        (folder/'program.mem').write_text(''.join(f'{image.get(i,255):02x}\n' for i in range(4096)))
        shutil.copy2(generated/'jt8051.uc',folder/'jt8051.uc');stimulus(cases,folder/'cases.txt')
    results=[];negative=[];first_executable=None
    for clock in a.clocks:
        executable=compile_case(clock,f'compile-{clock}')
        if first_executable is None:first_executable=executable
        for label,rom in (('creative',a.creative),('anchor',a.anchor)):
            folder=out/f'{label}-{clock}';inputs(folder,rom)
            print('RUN',label,clock,'cases',len(cases),flush=True)
            run([executable],folder,'simulation.log')
            require('PASS LIMITS' in (folder/'simulation.log').read_text(),'limits pass marker')
            entry=dict(profile=label,clock_hz=clock,result='pass',firmware_file_sha256=sha(rom),
                trace_sha256=sha(folder/'trace.csv'),cases=analyze(folder/'trace.csv',cases))
            (folder/'result.json').write_text(json.dumps(entry,indent=2)+'\n');results.append(entry)
            print('PASS',label,clock,flush=True)
    if a.negative_controls:
        folder=out/'negative-length';inputs(folder,a.creative)
        expected='completion arrives at specified byte count'
        run([first_executable,'+FILTER=0','+BAD_LENGTH=1'],folder,'simulation.log',expected)
        negative.append(dict(name='host-N-instead-of-N-minus-one',result='rejected',assertion=expected))
        executable=compile_case(a.clocks[0],'compile-negative-irq',True)
        folder=out/'negative-irq-race';inputs(folder,a.creative)
        race_case=next(c['id'] for c in cases if c['irq_race'])
        expected='new IRQ survives simultaneous status acknowledgement'
        run([executable,f'+FILTER={race_case}'],folder,'simulation.log',expected)
        negative.append(dict(name='IRQ-ack-priority',result='rejected',assertion=expected,
            mutant_sha256=sha(out/'compile-negative-irq/mutant_sb_mcu_bridge.sv')))
    comparisons=[]
    for profile in ('creative','anchor'):
        runs=[r for r in results if r['profile']==profile]
        for other in runs[1:]:
            for left,right in zip(runs[0]['cases'],other['cases']):
                require(left['id']==right['id'] and left['dac_sha256']==right['dac_sha256'],'cross-clock samples')
                comparisons.append(dict(profile=profile,case=left['id'],clock_hz=other['clock_hz'],equal=True))
    require(before=={x.relative_to(ROOT).as_posix():sha(x) for x in tracked},'sources changed')
    result=dict(result='pass',source_hashes=before,generated_hashes=manifest['generated'],core_commit=git('rev-parse','HEAD'),
        quick=a.quick,stimulus_sha256=sha(out/'cases.json'),runs=results,cross_clock=comparisons,
        negative_controls=negative,rtl_changed=False,hardware_test=False,timing_closed=False)
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n');print('PASS LIMITS QUALIFICATION',flush=True)

if __name__=='__main__':main()
