#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Trace ADPCM continuation/queue/auto-init and high-speed DSP modes locally."""
import argparse,json,os,shutil,statistics,subprocess
from pathlib import Path
from qualify_fidelity import ROOT,sha,require,difference,read_trace,dac
from firmware_identity import load_hex
from build_cleanup import remove_compiler_cache

PAYLOAD=[0x80,0x12,0x37,0x55,0xab,0xee,0x90,0x71,0x24,0x62,0xcd,0x0f,0x83,0x59,0xa6,0x47,0xd8,0x35]
FORMATS=[('4bit',2,0x75),('2.6bit',3,0x77),('2bit',4,0x17)]

def score(rows):
    checks=[]
    for case,expected in ((100,[j*13+7 for j in range(16)]),
                          (101,[j*17+9 for j in range(8)]),
                          (102,[j*17+11 for j in range(4)]),
                          (103,[j*17+3 for j in range(8)])):
        comparison=difference(dac(rows,case),expected)
        require(comparison['equal'],f'high-speed PCM ordering case {case}: {comparison}')
        checks.append(dict(case=case,pcm_order=comparison))
    for case in (100,102):
        points=[r['oscillator'] for r in rows if r['case']==case and r['event']=='dac']
        intervals=[b-a for a,b in zip(points,points[1:])]
        require(max(intervals)<600,'retained high-speed time constant must remain faster than 50 us')
        checks.append(dict(case=case,oscillator_intervals=dict(
            min=min(intervals),max=max(intervals),median=statistics.median(intervals))))
    late=[r['oscillator'] for r in rows if r['case']==103 and r['event']=='dac']
    require(max(b-a for a,b in zip(late,late[1:]))>960,'late DMA must create a visible interval beyond 80 us')
    checks.append(dict(case=103,late_dma='held request, no speculative sample, original bytes retained'))
    return checks

def observe(rows):
    observations=[]
    for mode,(label,factor,command) in enumerate(FORMATS):
        reference=dac(rows,mode*10)
        require(len(reference)==1+17*factor,'continuous ADPCM count')
        arrangements=[]
        for variant,name in ((1,'sequential-no-reference'),(2,'queued-shadow-length'),(3,'auto-init-DA')):
            observed=dac(rows,mode*10+variant)
            arrangements.append(dict(arrangement=name,sample_count=len(observed),
                compared_to_continuous=difference(reference,observed)))
        observations.append(dict(format=label,reference_command=command,continuous_samples=len(reference),
                                 arrangements=arrangements))
    return observations

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--creative',type=Path,required=True)
    p.add_argument('--anchor',type=Path,default=ROOT/'reference/snark-barker/firmware/sb.hex')
    p.add_argument('--clocks',type=int,nargs='+',default=[50000000,28125000])
    p.add_argument('--negative-controls',action='store_true')
    a=p.parse_args();out=a.output.resolve()
    require(out.is_relative_to(ROOT/'build'),'output must stay under build');out.mkdir(parents=True,exist_ok=False)
    cases=dict(payload=PAYLOAD,split_at=9,formats=FORMATS,arrangements=[
        'continuous','sequential-no-reference','queued-shadow-length','auto-init-DA'],
        high_speed=dict(single_91_bytes=[j*13+7 for j in range(16)],auto_90_bytes=[j*17+9 for j in range(8)],
        reused_91_bytes=[j*17+11 for j in range(4)],late_91_bytes=[j*17+3 for j in range(8)],
        late_dma_us=80,time_constant=233,nominal_period_us=23))
    (out/'cases.json').write_text(json.dumps(cases,indent=2)+'\n')
    env=os.environ.copy();env['PATH']='C:/msys64/ucrt64/bin;C:/msys64/usr/bin;'+env['PATH']
    env['VERILATOR_ROOT']=(ROOT/'work/toolchain/ucrt64/share/verilator').as_posix()
    ref=ROOT/'reference/jtcores';generated=ROOT/'build/mcu-deps'
    git=lambda *args:subprocess.check_output(['git','-c',f'safe.directory={ref.as_posix()}',
        '-C',str(ref),*args],text=True).strip()
    require(git('rev-parse','HEAD')=='f64dbe2fd4a93df954d74248bf65b4abe8d97a57','core pin')
    manifest=json.loads((generated/'manifest.json').read_text())
    for rel,digest in manifest['sources'].items():require(sha(ref/rel)==digest,'upstream source '+rel)
    for name,digest in manifest['generated'].items():require(sha(generated/name)==digest,'microcode '+name)
    sources=sorted((ref/'modules/jt8051/hdl').glob('*.v'))+[
        ROOT/'rtl/mcu/sb_mcu.sv',ROOT/'rtl/mcu/sb_mcu_bridge.sv',ROOT/'rtl/mcu/sb_mcu_iram.sv',ROOT/'tests/sb_streams_tb.sv']
    tracked=sources+[Path(__file__),ROOT/'tools/qualify_fidelity.py',ROOT/'tools/firmware_identity.py',ROOT/'tools/build_cleanup.py']
    before={x.relative_to(ROOT).as_posix():sha(x) for x in tracked}
    def run(command,folder,log,expected_failure=None):
        with (folder/log).open('w') as f:
            code=subprocess.run([str(x) for x in command],cwd=folder,env=env,stdout=f,stderr=subprocess.STDOUT).returncode
        text=(folder/log).read_text()
        if expected_failure:require(code!=0 and expected_failure in text,text[-5000:])
        else:require(code==0,text[-5000:])
    def compile_case(clock,label,mutant=False):
        folder=out/label;folder.mkdir();(folder/'tmp').mkdir()
        env.update(TEMP=str(folder/'tmp'),TMP=str(folder/'tmp'),TMPDIR=str(folder/'tmp'))
        for name in manifest['generated']:shutil.copy2(generated/name,folder/name)
        selected=list(sources)
        if mutant:
            wrapper=ROOT/'rtl/mcu/sb_mcu.sv';text=wrapper.read_text()
            old='.cold_reset_n(reset_n)';require(text.count(old)==1,'warm reset mutation site')
            local=folder/'mutant_sb_mcu.sv';local.write_text(text.replace(old,'.cold_reset_n(reset_n && !bridge_reset)'))
            selected[selected.index(wrapper)]=local
        run([ROOT/'work/toolchain/ucrt64/bin/verilator_bin.exe','--cc','--exe','--main','--timing','--assert',
            '-DSIMULATION','-Wno-fatal','--top-module','sb_streams_tb','--Mdir','obj_dir','-I'+folder.as_posix(),
            '-CFLAGS','-std=c++20 -D_GLIBCXX_USE_CXX11_ABI=0',f'-GCLOCK_HZ={clock}']+selected,folder,'compile.log')
        run(['C:/msys64/ucrt64/bin/mingw32-make.exe','-C','obj_dir','-f','Vsb_streams_tb.mk','-j2'],folder,'build.log')
        remove_compiler_cache(folder)
        return folder/'obj_dir/Vsb_streams_tb.exe'
    def inputs(folder,firmware):
        folder.mkdir();image=load_hex(firmware)
        (folder/'program.mem').write_text(''.join(f'{image.get(i,255):02x}\n' for i in range(4096)))
        (folder/'stimulus.mem').write_text(''.join(f'{v:02x}\n' for v in PAYLOAD))
        shutil.copy2(generated/'jt8051.uc',folder/'jt8051.uc')
    results=[];traces={};negatives=[]
    for clock in a.clocks:
        executable=compile_case(clock,f'compile-{clock}')
        for label,firmware in (('creative',a.creative),('anchor',a.anchor)):
            folder=out/f'{label}-{clock}';inputs(folder,firmware);run([executable],folder,'simulation.log')
            require('PASS STREAM HARNESS' in (folder/'simulation.log').read_text(),'pass marker')
            rows=read_trace(folder/'trace.csv');traces[label,clock]=rows
            entry=dict(profile=label,clock_hz=clock,harness_result='pass',firmware_file_sha256=sha(firmware),
                trace_sha256=sha(folder/'trace.csv'),high_speed=score(rows),adpcm=observe(rows))
            (folder/'result.json').write_text(json.dumps(entry,indent=2)+'\n');results.append(entry)
            print(label,clock,'stream protocol/high-speed PASS; continuation observations recorded',flush=True)
    cross_firmware=[];cross_clock=[]
    ids=[mode*10+v for mode in range(3) for v in range(4)]+[100,101,102,103]
    for clock in a.clocks:
        cross_firmware.append(dict(clock_hz=clock,cases=[dict(case=i,comparison=difference(
            dac(traces['creative',clock],i),dac(traces['anchor',clock],i))) for i in ids]))
    for label in ('creative','anchor'):
        for clock in a.clocks[1:]:
            for case in ids:
                comparison=difference(dac(traces[label,a.clocks[0]],case),dac(traces[label,clock],case))
                require(comparison['equal'],'sample sequence changed with system clock')
                cross_clock.append(dict(profile=label,clock_hz=clock,case=case,comparison=comparison))
    if a.negative_controls:
        executable=compile_case(a.clocks[0],'compile-negative-warm-clear',True)
        folder=out/'negative-warm-clear';inputs(folder,a.creative)
        expected='high-speed reset retains speaker'
        run([executable,'+NEGATIVE=1'],folder,'simulation.log',expected)
        negatives.append(dict(name='warm-clear',result='rejected',assertion=expected,
            mutated_source_sha256=sha(out/'compile-negative-warm-clear/mutant_sb_mcu.sv')))
        rows=[dict(r) for r in traces['creative',a.clocks[0]]]
        target=next(i for i,r in enumerate(rows) if r['case']==102 and r['event']=='dac')
        rows[target]['value']^=1
        try:score(rows)
        except AssertionError as error:
            require('PCM ordering case 102' in str(error),'specific PCM rejection')
            negatives.append(dict(name='corrupt-resumed-PCM',result='rejected',assertion=str(error)))
        else:raise AssertionError('corrupt resumed PCM escaped comparator')
        (out/'negative-controls.json').write_text(json.dumps(negatives,indent=2)+'\n')
    require(before=={x.relative_to(ROOT).as_posix():sha(x) for x in tracked},'sources changed during execution')
    result=dict(harness_result='pass',source_hashes=before,core_commit=git('rev-parse','HEAD'),
        generated_hashes=manifest['generated'],stimulus_sha256=sha(out/'cases.json'),runs=results,
        cross_firmware=cross_firmware,cross_clock=cross_clock,negative_controls=negatives,
        hardware_test=False,silicon_timing_validated=False,rtl_changed=False,
        observation_policy='ADPCM arrangement comparisons are observations, not required equal or silicon-validated')
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    print('PASS stream protocol, high-speed, clock stability and requested negative controls',flush=True)

if __name__=='__main__':main()
