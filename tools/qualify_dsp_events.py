#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Four-state event-collision, ideal mute and overload/reset DSP filter checks."""
import argparse,json,os,subprocess
from pathlib import Path
from qualify_card import ROOT,sha,require
from qualify_audio_aperture import rows
from dsp_event_model import Model,segments,crosscheck,emit,np

def analyze(folder,clock,rate):
    events=rows(folder/'events.csv');jobs=rows(folder/'jobs.csv');dsp=rows(folder/'dsp.csv');reference=list(segments(events,clock,rate,2048))
    require(len(dsp)==2048 and len(reference)<=len(jobs)<=len(reference)+6,'event stress coverage')
    integer=Model(clock,True);floating=Model(clock);worst=0.;errors=[];published=0;durations=[set(),set()];latency=[]
    for expected,actual in zip(reference,jobs):
        require((actual['duration'],actual['code'],actual['mute'],bool(actual['publish']))==(expected['cycles'],expected['code'],expected['mute'],expected['publish']),'stress event duration and source')
        durations[expected['mute']].add(expected['cycles']);integer.tick(expected['cycles'],expected['code'],expected['mute']);floating.tick(expected['cycles'],expected['code'],expected['mute'])
        require([actual['s0'],actual['s1'],actual['s2']]==integer.state,'stress event integer states')
        worst=max(worst,max(abs(a/(1<<28)-b) for a,b in zip(integer.state,floating.state)))
        if expected['publish']:
            require((dsp[published]['tag'],dsp[published]['cycle'],dsp[published]['value'])==(published,actual['cycle'],integer.state[2]),'stress event output matches committed state')
            errors.append(integer.state[2]/(1<<28)-floating.state[2]);latency.append(actual['cycle']-expected['end']);published+=1
    require(published==2048 and worst<5e-6,'stress floating reference')
    limit=(clock+1535999)//1536000;require(all(d==set(range(1,limit+1)) for d in durations),'every event duration in both mute modes')
    return dict(frames=2048,event_jobs=len(reference),source_changes=len(events)-1,durations_per_mode=[len(d) for d in durations],all_durations_both_modes=True,
        exact_intervals=True,exact_three_states=True,state_max_error_volts=worst,output_max_error_volts=float(np.max(np.abs(errors))),
        output_rms_error_volts=float(np.sqrt(np.mean(np.array(errors)**2))),latency_cycles=[min(latency),max(latency)],overflow_halts=True,reset_and_pending_disable=True)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'local output');out.mkdir(parents=True,exist_ok=False)
    core=ROOT/'rtl/analog/sb_dsp_event_filter.sv';bench=ROOT/'tests/sb_dsp_event_filter_tb.sv'
    tracked=[core,bench,ROOT/'rtl/analog/sb_dsp_event_coeffs.svh',Path(__file__)]+[ROOT/'tools'/n for n in ('dsp_event_model.py','dac_switched_model.py','dac_linear_model.py','mixer_model.py','qualify_card.py','qualify_audio_aperture.py')]
    before={f.relative_to(ROOT).as_posix():sha(f) for f in tracked};require((ROOT/'rtl/analog/sb_dsp_event_coeffs.svh').read_text(encoding='utf-8')==emit(),'generated event table')
    (out/'inputs.json').write_text(json.dumps(dict(source_hashes=before),indent=2)+'\n',encoding='utf-8')
    runtime=ROOT/'work/icarus/ucrt64/bin';compiler=runtime/'iverilog.exe';simulator=runtime/'vvp.exe'
    package=json.loads((ROOT/'work/icarus/package.json').read_text(encoding='utf-8'));binaries={f.name:sha(f) for f in (compiler,simulator)}
    require(package['sha256']=='fd4d7d7cb60cda1eb437f5476673503d92964cf47ce6c11b460eb3bd05c43582','identified Icarus package')
    env=os.environ.copy();env['PATH']=str(runtime)+';C:/msys64/ucrt64/bin;C:/msys64/usr/bin;'+env['PATH'];runs=[]
    version=subprocess.run([str(compiler),'-V'],env=env,capture_output=True,text=True,check=True).stdout.splitlines()[0]
    for clock in (50000000,28125000):
        for rate in (192000,384000):
            folder=out/f'{clock}-{rate}';folder.mkdir();(folder/'tmp').mkdir();env.update(TEMP=str(folder/'tmp'),TMP=str(folder/'tmp'),TMPDIR=str(folder/'tmp'));print('RUN DSP EVENT STRESS',clock,rate,flush=True)
            for command,logname in (([compiler,'-g2012','-s','sb_dsp_event_filter_tb','-I'+str(ROOT/'rtl/analog'),f'-Psb_dsp_event_filter_tb.CLOCK_HZ={clock}',f'-Psb_dsp_event_filter_tb.OUTPUT_HZ={rate}','-o','event.vvp',core,bench],'compile.log'),([simulator,'event.vvp'],'simulation.log')):
                with (folder/logname).open('w') as log:code=subprocess.run([str(x) for x in command],cwd=folder,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=180).returncode
                require(code==0,(folder/logname).read_text()[-5000:])
            require('PASS DSP EVENT STRESS frames=2048' in (folder/'simulation.log').read_text(),'stress pass marker');analysis=analyze(folder,clock,rate)
            print('PASS DSP EVENT STRESS',analysis,flush=True);runs.append(dict(name=folder.name,result='pass',clock_hz=clock,rate=rate,analysis=analysis,artifact_hashes={f.name:sha(f) for f in folder.iterdir() if f.suffix in ('.csv','.log')}))
    require(before=={f.relative_to(ROOT).as_posix():sha(f) for f in tracked} and binaries=={f.name:sha(f) for f in (compiler,simulator)},'source and tool identities')
    (out/'result.json').write_text(json.dumps(dict(result='pass',source_hashes=before,runs=runs,model_crosscheck=crosscheck(),runtime=dict(version=version,package=package,binary_hashes=binaries),firmware_used=False,board_test=False),indent=2)+'\n',encoding='utf-8')
if __name__=='__main__':main()
