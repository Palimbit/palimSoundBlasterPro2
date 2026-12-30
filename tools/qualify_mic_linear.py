#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Qualify isolated authored linear microphone RTL, AGC off."""
import argparse,bisect,csv,json,os,shutil,subprocess
from pathlib import Path
from qualify_card import ROOT,sha,require
from build_cleanup import remove_compiler_cache
from mic_model import Linear,BIAS_Q36,DAC_STEP_Q36,adc,emit,rounding

def rows(path):
    with path.open() as f:return [{k:int(v) for k,v in r.items()} for r in csv.DictReader(f)]

def analyze(folder,clock):
    events=rows(folder/'events.csv');trace=rows(folder/'trace.csv');worst=0.;clips=0;peak=0.;total=0
    for epoch,count in ((0,65536),(1,1024)):
        es=[e for e in events if e['epoch']==epoch];ys=[r for r in trace if r['epoch']==epoch];require(count<=len(ys)<=count+40,'microphone finite coverage')
        require(es[0]['cycle']==1,'microphone first source interval');starts=[e['cycle'] for e in es];prefix=[0]
        for a,b in zip(es,es[1:]):prefix.append(prefix[-1]+a['source']*(b['cycle']-a['cycle']))
        def integral(t):
            if not t:return 0
            i=bisect.bisect_right(starts,t)-1;return prefix[i]+es[i]['source']*(t-starts[i]+1)
        integer=Linear(clock,True);floating=Linear(clock);previous=0
        for i,row in enumerate(ys[:count]):
            end=((i+1)*clock+1535999)//1536000;n=end-previous;area=integral(end)-integral(previous);q,r=divmod(abs(area),n);u=(-1 if area<0 else 1)*(q+(2*r>=n))
            y=integer.tick(u,n);yf=floating.tick(u/(1<<28),n);absolute=y+BIAS_Q36
            require([row['s'+str(j)] for j in range(5)]==integer.state,'microphone integer states')
            require(row['tag']==i and row['cycle']==end+30,'microphone timestamp and latency')
            require(row['volts']==rounding(absolute,8) and row['adc']==adc(y),'microphone voltage and ADC scaling')
            clipped=absolute<0 or absolute>255*DAC_STEP_Q36;require(bool(row['clipped'])==clipped,'microphone ADC clipping indication')
            if epoch==1:require(row['adc']==129 and row['volts']==rounding(BIAS_Q36,8) and all(row['s'+str(j)]==0 for j in range(5)),'microphone clean epoch restart')
            clips+=clipped;worst=max(worst,abs(y/(1<<36)-yf));peak=max(peak,max(abs(v)/(1<<36) for v in integer.state));previous=end;total+=1
    require(worst<10e-6 and clips>0,'microphone numeric error and clipping exercised')
    return dict(fine_frames=total,integer_states_exact=True,adc_scaling_exact=True,adc_clipped_frames=clips,max_numeric_error_volts=worst,
        peak_state_volts=peak,quiet_adc_code=129,represented_close_to_output_cycles=30,clean_restart_frames=1024,agc_implemented=False)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--probe',action='store_true');a=p.parse_args()
    out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'local output');out.mkdir(parents=True,exist_ok=False)
    sources=[ROOT/'rtl/analog'/n for n in ('sb_mic_linear.sv','sb_audio_fast_aperture.sv')];bench=ROOT/'tests/sb_mic_linear_tb.sv'
    tracked=sources+[ROOT/'rtl/analog/sb_mic_linear_coeffs.svh',bench]+[ROOT/'tools'/n for n in ('mic_model.py','audio_output_model.py','dac_volume_model.py','dac_switched_model.py','dac_linear_model.py','qualify_card.py','build_cleanup.py','low_disk_make.mk')]+[Path(__file__)]
    require((ROOT/'rtl/analog/sb_mic_linear_coeffs.svh').read_text(encoding='utf-8')==emit(),'microphone generated coefficients')
    require(f"BIAS=40'sd{BIAS_Q36}" in sources[0].read_text(),'microphone bias constant')
    before={p.relative_to(ROOT).as_posix():sha(p) for p in tracked};(out/'inputs.json').write_text(json.dumps(dict(source_hashes=before),indent=2)+'\n',encoding='utf-8')
    env=os.environ.copy();env['PATH']='C:/msys64/ucrt64/bin;C:/msys64/usr/bin;'+env['PATH'];env['VERILATOR_ROOT']=(ROOT/'work/toolchain/ucrt64/share/verilator').as_posix();env['MAKEFILES']=(ROOT/'tools/low_disk_make.mk').as_posix()
    compiler=ROOT/'work/toolchain/ucrt64/bin/verilator_bin.exe';make=Path('C:/msys64/ucrt64/bin/mingw32-make.exe');tools={str(p):sha(p) for p in (compiler,make)}
    cases=[(str(c),c,None) for c in ((50000000,) if a.probe else (50000000,28125000))]
    if not a.probe:cases += [('negative-retention',50000000,('begin state[i]<=0;next_state[i]<=0;end','begin state[i]<=state[i];next_state[i]<=0;end','microphone integer states')),('negative-bias',50000000,(f"BIAS=40'sd{BIAS_Q36}",f"BIAS=40'sd{128*DAC_STEP_Q36}",'microphone voltage and ADC scaling'))]
    runs=[]
    for name,clock,mutation in cases:
        folder=out/name;folder.mkdir();(folder/'tmp').mkdir();env.update(TEMP=str(folder/'tmp'),TMP=str(folder/'tmp'),TMPDIR=str(folder/'tmp'));chosen=list(sources);mutant=None
        if mutation:
            original=sources[0].read_text();require(original.count(mutation[0])==1,'unique mic mutation');mutant=folder/sources[0].name;mutant.write_text(original.replace(mutation[0],mutation[1]));chosen[0]=mutant
        print('COMPILE MIC',name,flush=True)
        commands=(([compiler,'--cc','--exe','--main','--timing','--assert','-Wno-fatal','--top-module','sb_mic_linear_tb','--Mdir','obj_dir','-I'+str(ROOT/'rtl/analog'),'-CFLAGS','-std=c++20 -D_GLIBCXX_USE_CXX11_ABI=0',f'-GCLOCK_HZ={clock}',bench]+chosen,'compile.log'),([make,'-C','obj_dir','-f','Vsb_mic_linear_tb.mk','-j2'],'build.log'))
        for cmd,logname in commands:
            with (folder/logname).open('w') as log:code=subprocess.run(list(map(str,cmd)),cwd=folder,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
            require(code==0,(folder/logname).read_text()[-5000:])
        remove_compiler_cache(folder)
        with (folder/'simulation.log').open('w') as log:code=subprocess.run([str(folder/'obj_dir/Vsb_mic_linear_tb.exe')],cwd=folder,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
        require(code==0 and 'PASS MIC' in (folder/'simulation.log').read_text(),(folder/'simulation.log').read_text()[-3000:])
        if mutation:
            try:analyze(folder,clock)
            except RuntimeError as exc:require(str(exc)==mutation[2],'specific mic mutation '+str(exc));analysis=None
            else:raise RuntimeError('mic negative must fail')
        else:analysis=analyze(folder,clock)
        runs.append(dict(name=name,clock_hz=clock,result='rejected' if mutation else 'pass',analysis=analysis,assertion=mutation[2] if mutation else None,mutant_sha256=sha(mutant) if mutant else None,artifact_hashes={p.name:sha(p) for p in folder.iterdir() if p.suffix in ('.csv','.log')}))
        (out/'checkpoint.json').write_text(json.dumps(dict(source_hashes=before,runs=runs),indent=2)+'\n',encoding='utf-8');print('PASS MIC',name,flush=True)
    require(before=={p.relative_to(ROOT).as_posix():sha(p) for p in tracked},'microphone sources unchanged')
    (out/'result.json').write_text(json.dumps(dict(result='pass',probe=a.probe,source_hashes=before,tools=tools,runs=runs,firmware_used=False,agc_implemented=False,integrated_with_adc=False,board_test=False,fitter_run=False),indent=2)+'\n',encoding='utf-8')
if __name__=='__main__':main()
