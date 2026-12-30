#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise two CMS chips, all voices, noise and live register transitions."""
import argparse,bisect,csv,json,math,os,subprocess
from pathlib import Path
from qualify_card import ROOT,sha,require
from build_cleanup import remove_compiler_cache
from qualify_audio_aperture import rows
from cms_prefilter_model import FAST_HZ,Model,experiment,np
from mixer_model import transfer

STAGES=['single-tone','twelve-tones','noise-0','noise-1','noise-2','noise-3','tone-and-noise','live-registers','mute-decay','resume']

def normalized(a,b):return -(((a+b)*(1<<28)+8160)//16320)

def band_rms(values,rate):
    values=np.asarray(values,dtype=float);require(len(values)>=128,'enough samples for band estimate')
    window=np.hanning(len(values));spectrum=np.fft.rfft(values*window);f=np.fft.rfftfreq(len(values),1/rate)
    mask=(f>=20)&(f<=18000);energy=2*np.sum(np.abs(spectrum[mask])**2)/(len(values)**2*np.mean(window**2))
    return float(np.sqrt(energy))

def analyze(folder,clock,rate,trace_path=None):
    events=rows(folder/'events.csv');fast=rows(folder/'fast.csv');actual=rows(trace_path or folder/'trace.csv');markers=rows(folder/'markers.csv');writes=rows(folder/'writes.csv')
    require([m['stage'] for m in markers]==list(range(10)) and markers[0]['cycle']==1,'all ten stimulus stages')
    require(events[0]['cycle']==1 and all(a['cycle']<b['cycle'] for a,b in zip(events,events[1:])),'ordered raw source events')
    for r in events:
        require(all(0<=r[k]<=16320 and r[k]%64==0 for k in ('c0l','c0r','c1l','c1r')),'public CMS integer scale')
        require((r['left'],r['right'])==(normalized(r['c0l'],r['c1l']),normalized(r['c0r'],r['c1r'])),'two-chip stereo source mapping')
    nout=len(actual);require(nout>=27904 and len(fast)==nout*(FAST_HZ//rate),'complete fast/reduced sample counts')
    starts=[r['cycle'] for r in events];prefix=[[0],[0]]
    for a,b in zip(events,events[1:]):
        for c,k in enumerate(('left','right')):prefix[c].append(prefix[c][-1]+a[k]*(b['cycle']-a['cycle']))
    def integral(t,c):
        if t==0:return 0
        i=bisect.bisect_right(starts,t)-1;return prefix[c][i]+events[i][('left','right')[c]]*(t-starts[i]+1)
    integer=[Model(clock,True),Model(clock,True)];floating=[Model(clock),Model(clock)];selected=[];last=0;max_error=0.0
    for i,r in enumerate(fast):
        end=((i+1)*clock+FAST_HZ-1)//FAST_HZ;period=end-last
        require(r['index']==i and r['cycles']==period,'fast sequence and duration')
        for c in range(2):
            area=integral(end,c)-integral(last,c);q,remainder=divmod(abs(area),period);mean=(-1 if area<0 else 1)*(q+(2*remainder>=period))
            require(r[('in_l','in_r')[c]]==mean,'complex source interval mean mismatch')
            integer[c].tick(mean,period);floating[c].tick(mean/(1<<28),period)
        expected=integer[0].state+integer[1].state;observed=[r[k] for k in ('s0l','s1l','s2l','s0r','s1r','s2r')]
        require(observed==expected,'complex source six-state mismatch')
        max_error=max(max_error,max(abs(x/(1<<28)-y) for x,y in zip(observed,floating[0].state+floating[1].state)))
        if (i+1)%(FAST_HZ//rate)==0:selected.append((end,r['s2l'],r['s2r']))
        last=end
    for i,(r,(end,l,rr)) in enumerate(zip(actual,selected)):
        require(r['index']==i and r['cycle']==end+25 and (r['left'],r['right'])==(l,rr),'reduced CMS data and phase')
    require(max_error<1e-6,'fixed-point state error below 1uV in test scale')
    reference=[];temporal=[]
    for c,k in enumerate(('left','right')):
        continuous,detail=experiment([dict(cycle=r['cycle'],left=r[k]) for r in events],clock,rate,nout)
        observed=np.array([r[k]/(1<<28) for r in actual]);require(np.array_equal(observed,np.array([s[2] for s in continuous])),'independent complete-path schedule')
        exact=np.array([s[3] for s in continuous]);reference.append(exact);delta=observed-exact
        temporal.append(dict(max_error_volts=float(np.max(np.abs(delta))),rms_error_volts=float(np.sqrt(np.mean(delta*delta)))))
    observed=np.array([[r['left'],r['right']] for r in actual])/(1<<28);reference=np.column_stack(reference)
    sample_ends=np.array([r['cycle']-25 for r in actual]);groups={};dc=abs(transfer(0)[2])
    for i,m in enumerate(markers):
        stop=markers[i+1]['cycle'] if i<9 else int(sample_ends[-1])+1
        positions=np.flatnonzero((sample_ends>=m['cycle'])&(sample_ends<stop));require(len(positions)>=128,'stage sample coverage')
        settled=positions[64:];rms=[];signal=[];db=[]
        for c in range(2):
            error=band_rms(observed[settled,c]-reference[settled,c],rate);wanted=band_rms(reference[settled,c],rate)
            rms.append(error);signal.append(wanted);db.append(20*math.log10(max(error/dc,1e-20)))
        groups[STAGES[i]]=dict(stage=i,outputs=len(positions),fft_bin_hz=rate/len(settled),band_error_rms_volts=rms,band_error_db_one_chip_dc_span=db,
            reference_band_rms_volts=signal,temporal_max_error_volts=[float(np.max(np.abs(observed[positions,c]-reference[positions,c]))) for c in range(2)])
        late_events=[r for r in events if r['cycle']>=sample_ends[settled[0]] and r['cycle']<stop]
        if 2<=i<=5:
            require(len(late_events)>10 and all(r['c1l']==r['c1r']==0 and r['left']==r['right'] for r in late_events),'four centered single-chip noise modes active')
            groups[STAGES[i]]['raw_event_changes']=len(late_events)
        if i in (1,6):
            require(all(any(r[k]>0 for r in late_events) for k in ('c0l','c0r','c1l','c1r')),'both chips and stereo channels active')
            programmed=[w for w in writes if w['stage']==i]
            for chip in (0,1):
                require(all(any(w['chip']==chip and w['address']==v and w['value']>0 for w in programmed) for v in range(6)),'all twelve voices programmed')
                require(any(w['chip']==chip and w['address']==20 and w['value']==63 for w in programmed),'all voice tone gates enabled')
        if i==0:require(all(actual[j]['right']==0 for j in positions),'single-left stage has silent right output')
        if i==8:
            require(np.max(np.abs(observed[positions[:8],:]))>128/(1<<28),'mute retains charged RC response')
            require(np.max(np.abs(observed[positions[-32:],:]))<128/(1<<28),'mute decays to quantization tail')
        if i==9:require(np.max(np.abs(observed[positions,:]))>.001,'source resumes after mute')
    dynamic=[w for w in writes if w['stage']==7];require(len(dynamic)==128*7 and {w['chip'] for w in dynamic}=={0,1},'128 live register update groups')
    worst=max(max(g['band_error_db_one_chip_dc_span']) for g in groups.values())
    return dict(output_samples=nout,fast_samples=len(fast),raw_events=len(events),register_writes=len(writes),
        exact_mean=True,exact_six_states=True,exact_source_mapping=True,integer_float_state_max_error_volts=max_error,
        continuous_temporal_errors=temporal,stages=groups,worst_stage_band_error_db=worst,band_error_below_minus80=worst< -80,
        band_definition='20 Hz to 18 kHz; Hann-windowed RMS estimate after first 64 outputs of each stage',
        normalization='one public full-chip span = -1 equivalent V; reference dB magnitude is |branch DC gain| times 1 V',
        scope='two unchanged native CMS models and ideal linear circuit; not silicon noise verification or physical gain calibration')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--negative-controls',action='store_true')
    p.add_argument('--clocks',nargs='+',type=int,default=[50000000,28125000]);p.add_argument('--rates',nargs='+',type=int,default=[192000,384000]);a=p.parse_args()
    out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'local output');out.mkdir(parents=True,exist_ok=False)
    names=['rtl/card/sb_cms_pair.sv','reference/saa1099/saa1099.sv','rtl/analog/sb_audio_fast_aperture.sv','rtl/analog/sb_cms_prefilter.sv','tests/sb_cms_complex_tb.sv']
    sources=[ROOT/n for n in names];tracked=sources+[ROOT/'rtl/analog/sb_cms_prefilter_coeffs.svh',Path(__file__)]+[ROOT/'tools'/n for n in ('cms_prefilter_model.py','mixer_model.py','dac_switched_model.py','qualify_card.py','qualify_audio_aperture.py','build_cleanup.py')]
    before={f.relative_to(ROOT).as_posix():sha(f) for f in tracked};dep=json.loads((ROOT/'docs/cms-dependency.json').read_text(encoding='utf-8'))
    require(sha(sources[1])==dep['files']['saa1099.sv'],'pinned unmodified CMS');(out/'inputs.json').write_text(json.dumps(dict(source_hashes=before),indent=2)+'\n',encoding='utf-8')
    env=os.environ.copy();env['PATH']='C:/msys64/ucrt64/bin;C:/msys64/usr/bin;'+env['PATH'];env['VERILATOR_ROOT']=(ROOT/'work/toolchain/ucrt64/share/verilator').as_posix()
    cases=[(f'{c}-{r}',c,r,0,0,None) for c in a.clocks for r in a.rates]
    if a.negative_controls:cases += [('negative-stereo-fold',50000000,384000,1,0,'two-chip stereo source mapping'),('negative-reset-on-write',50000000,384000,0,1,'continuous branch cadence under register writes')]
    runs=[]
    for name,clock,rate,fold,clear,rejection in cases:
        folder=out/name;folder.mkdir();(folder/'tmp').mkdir();env.update(TEMP=str(folder/'tmp'),TMP=str(folder/'tmp'),TMPDIR=str(folder/'tmp'))
        print('RUN COMPLEX CMS',name,flush=True)
        commands=[([ROOT/'work/toolchain/ucrt64/bin/verilator_bin.exe','--cc','--exe','--main','--timing','--assert','-Wno-fatal','--top-module','sb_cms_complex_tb','--Mdir','obj_dir','-I'+str(ROOT/'rtl/analog'),'-CFLAGS','-std=c++20 -D_GLIBCXX_USE_CXX11_ABI=0',f'-GCLOCK_HZ={clock}',f'-GOUTPUT_HZ={rate}',f'-GSTEREO_FOLD={fold}',f'-GRESET_ON_WRITE={clear}']+sources,'compile.log'),
            (['C:/msys64/ucrt64/bin/mingw32-make.exe','-C','obj_dir','-f','Vsb_cms_complex_tb.mk','-j2'],'build.log'),([folder/'obj_dir/Vsb_cms_complex_tb.exe'],'simulation.log')]
        for cmd,logname in commands:
            with (folder/logname).open('w') as log:code=subprocess.run([str(x) for x in cmd],cwd=folder,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
            if clear and logname=='simulation.log':require(code!=0 and rejection in (folder/logname).read_text(),'specific register-reset negative')
            else:require(code==0,(folder/logname).read_text()[-5000:])
            if logname=='build.log':remove_compiler_cache(folder)
        if rejection:
            if fold:
                try:analyze(folder,clock,rate)
                except RuntimeError as exc:
                    require(str(exc)==rejection,'specific stereo rejection');(folder/'analysis.log').write_text(str(exc)+'\n',encoding='utf-8')
                else:raise RuntimeError('negative must fail')
            run=dict(name=name,result='rejected',assertion=rejection)
        else:
            result=analyze(folder,clock,rate);run=dict(name=name,result='pass',clock_hz=clock,rate=rate,analysis=result)
            print('PASS COMPLEX CMS',name,'samples',result['output_samples'],'worst band error',result['worst_stage_band_error_db'],flush=True)
        run.update(stereo_fold=fold,reset_on_write=clear,artifact_hashes={n:sha(folder/n) for n in ('events.csv','fast.csv','trace.csv','markers.csv','writes.csv','compile.log','simulation.log','analysis.log') if (folder/n).exists()});runs.append(run)
        (out/'checkpoint.json').write_text(json.dumps(dict(source_hashes=before,runs=runs),indent=2)+'\n',encoding='utf-8')
    if a.negative_controls:
        source=out/cases[0][0];bad=out/'negative-comparator';bad.mkdir();data=rows(source/'trace.csv');data[100]['left']+=1
        with (bad/'trace.csv').open('w',newline='') as stream:
            w=csv.DictWriter(stream,fieldnames=list(data[0]));w.writeheader();w.writerows(data)
        try:analyze(source,cases[0][1],cases[0][2],bad/'trace.csv')
        except RuntimeError as exc:
            require(str(exc)=='reduced CMS data and phase','specific comparator rejection');(bad/'analysis.log').write_text(str(exc)+'\n',encoding='utf-8')
        else:raise RuntimeError('corrupted trace must fail')
        runs.append(dict(name='negative-comparator',result='rejected',assertion='reduced CMS data and phase',
            artifact_hashes={n:sha(bad/n) for n in ('trace.csv','analysis.log')}))
    require(before=={f.relative_to(ROOT).as_posix():sha(f) for f in tracked},'unchanged sources')
    (out/'result.json').write_text(json.dumps(dict(result='pass',source_hashes=before,runs=runs,rtl_changed=False,area_rerun=False,
        scope='expanded isolated CMS test coverage; no full machine, new calibration or verified silicon oracle',board_test=False,firmware_used=False),indent=2)+'\n',encoding='utf-8')
if __name__=='__main__':main()
