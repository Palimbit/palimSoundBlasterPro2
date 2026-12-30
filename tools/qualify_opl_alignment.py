#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Native OPL/CMS frame alignment with an explicit synthetic DSP contribution."""
import argparse,bisect,json,os,subprocess
from pathlib import Path
from qualify_card import ROOT,sha,require
from build_cleanup import remove_compiler_cache
from qualify_audio_aperture import rows
from opl_context import inspect_context
from opl_prefilter_model import FAST_HZ,Model,continuous_samples,emit,crosscheck,np
from cms_prefilter_model import experiment


def analyze(folder,clock,rate):
    events=rows(folder/'events.csv');fast=rows(folder/'fast.csv');branches=rows(folder/'branches.csv');sums=rows(folder/'sum.csv');native=rows(folder/'native.csv');markers=rows(folder/'markers.csv')
    require(len(sums)==len(branches)==16384 and [r['stage'] for r in markers]==list(range(8)),'all aligned frames and stages')
    require(events[0]['cycle']==1 and all(r['opl']==r['pcm']*8192 for r in events),'OPL explicit PCM normalization')
    period=72*clock//3579545;require(len(native)>1000 and {b['cycle']-a['cycle'] for a,b in zip(native,native[1:])}<={period,period+1},'actual native OPL rational cadence')
    starts=[r['cycle'] for r in events];prefix=[0]
    for a,b in zip(events,events[1:]):prefix.append(prefix[-1]+a['opl']*(b['cycle']-a['cycle']))
    def integral(t):
        if t==0:return 0
        i=bisect.bisect_right(starts,t)-1;return prefix[i]+events[i]['opl']*(t-starts[i]+1)
    integer=Model(clock,True);floating=Model(clock);outputs=[];last=0;worst=0.0
    require(16384*(FAST_HZ//rate)<=len(fast)<=16384*(FAST_HZ//rate)+3,'fast trailing work is bounded')
    for i,r in enumerate(fast):
        end=((i+1)*clock+FAST_HZ-1)//FAST_HZ;n=end-last;area=integral(end)-integral(last);q,rem=divmod(abs(area),n)
        mean=(-1 if area<0 else 1)*(q+(2*rem>=n));require(r['index']==i and r['cycles']==n,'OPL exact-duration coefficient choice')
        require(r['input']==mean,'OPL fast interval integration');integer.tick(mean,n);floating.tick(mean/(1<<28),n)
        require([r['s0'],r['s1']]==integer.state,'OPL integer two-state mismatch')
        worst=max(worst,max(abs(a/(1<<28)-b) for a,b in zip(integer.state,floating.state)))
        if (i+1)%(FAST_HZ//rate)==0:outputs.append(r['s1'])
        last=end
    cms_references=[]
    for key in ('cms_l','cms_r'):
        model,_=experiment([dict(cycle=r['cycle'],left=r[key]) for r in events],clock,rate,16384);cms_references.append([r[2] for r in model])
    for i,(b,s) in enumerate(zip(branches,sums)):
        end=((i+1)*clock+rate-1)//rate;dsp=(i%64-32)*262144
        require(b['index']==i and b['cycle']==end+25 and b['opl']==outputs[i],'OPL publication timestamp and sample')
        require(b['cms_l']==round(cms_references[0][i]*(1<<28)) and b['cms_r']==round(cms_references[1][i]*(1<<28)),'CMS contribution retains its frame')
        require(s['tag']==i and s['cycle']==end+43+i%13 and s['dsp']==dsp,'collector uses sample tags despite variable DSP test latency')
        require((s['left'],s['right'])==(dsp+b['opl']+b['cms_l'],dsp+b['opl']+b['cms_r']),'aligned contribution sum mismatch')
    exact=continuous_samples(events,clock,rate,16384);actual=np.array(outputs[:16384])/(1<<28);error=actual-exact
    require(worst<1e-6,'OPL fixed-point states within 1uV of same averaged-input float model')
    mute_start=markers[4]['cycle'];mute_stop=markers[5]['cycle'];late=[r for r in events if mute_start+clock//10000<=r['cycle']<mute_stop]
    at_mute=events[bisect.bisect_right(starts,mute_start+clock//10000)-1]
    require(at_mute['pcm']==0 and all(r['pcm']==0 for r in late),'external OPL mute is observed as a held zero level')
    for r in events:
        if mute_start+clock//10000<=r['cycle']<mute_stop:require(r['opl']==0,'mute changes OPL source without resetting CMS')
    require(np.max(np.abs(actual[:4096]))>.001,'native FM contributes nonzero audio')
    muted=[b for b in branches if mute_start<=b['cycle']-25<mute_stop]
    require(max(abs(b['opl']) for b in muted[:16])>64 and max(abs(b['opl']) for b in muted[-128:])<64,'OPL mute retains and discharges its RC state')
    require(max(abs(b['cms_r']) for b in muted[-128:])>1000,'OPL mute leaves CMS running')
    return dict(frames=len(sums),fast_states=len(fast),native_sample_events=len(native),source_changes=len(events),
        exact_two_states=True,exact_cms_reference=True,exact_joined_frames=True,opl_cms_publication_latency_cycles=25,
        dsp_test_latency_cycles=[42,54],collector_latency_cycles=[43,55],integer_float_state_max_error_volts=worst,
        continuous_max_error_volts=float(np.max(np.abs(error))),continuous_rms_error_volts=float(np.sqrt(np.mean(error*error))),
        scope='read-only native OPL/CMS; DSP term is synthetic post-filter data; no full DSP DAC path or physical amplitude calibration')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--negative-controls',action='store_true')
    p.add_argument('--clocks',type=int,nargs='+',default=[50000000,28125000]);p.add_argument('--rates',type=int,nargs='+',default=[192000,384000]);a=p.parse_args()
    out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'local output');out.mkdir(parents=True,exist_ok=False)
    external,context=inspect_context()
    names=['rtl/analog/sb_audio_fast_aperture.sv','rtl/analog/sb_opl_prefilter.sv','rtl/analog/sb_cms_prefilter.sv','rtl/analog/sb_audio_frame_sum.sv','rtl/card/sb_cms_pair.sv','reference/saa1099/saa1099.sv','tests/sb_opl_alignment_tb.sv']
    sources=[ROOT/n for n in names];tracked=sources+[ROOT/'rtl/analog/sb_opl_prefilter_coeffs.svh',ROOT/'rtl/analog/sb_cms_prefilter_coeffs.svh',Path(__file__)]+[ROOT/'tools'/n for n in ('opl_prefilter_model.py','cms_prefilter_model.py','mixer_model.py','dac_switched_model.py','qualify_card.py','qualify_audio_aperture.py','opl_context.py','build_cleanup.py')]
    require((ROOT/'rtl/analog/sb_opl_prefilter_coeffs.svh').read_text(encoding='utf-8')==emit(),'OPL derived coefficients')
    before={f.relative_to(ROOT).as_posix():sha(f) for f in tracked};check=crosscheck()
    (out/'inputs.json').write_text(json.dumps(dict(source_hashes=before,external_context=context,model_crosscheck=check),indent=2)+'\n',encoding='utf-8')
    env=os.environ.copy();env['PATH']='C:/msys64/ucrt64/bin;C:/msys64/usr/bin;'+env['PATH'];env['VERILATOR_ROOT']=(ROOT/'work/toolchain/ucrt64/share/verilator').as_posix()
    cases=[(f'{c}-{r}',c,r,0,None,None) for c in a.clocks for r in a.rates]
    if a.negative_controls:cases += [('negative-frame-tag',50000000,384000,1,None,'audio frame protocol'),
        ('negative-publication',50000000,384000,0,('delay_count<=5;','delay_count<=4;'),'OPL and CMS publication phase'),
        ('negative-duration',50000000,384000,0,('long_period<=fast_cycles==CLOCK_HZ/FAST_HZ+1;',"long_period<=1'b0;"),'OPL exact-duration coefficient choice')]
    runs=[]
    for name,clock,rate,bad_tag,mutation,rejection in cases:
        folder=out/name;folder.mkdir();(folder/'tmp').mkdir();env.update(TEMP=str(folder/'tmp'),TMP=str(folder/'tmp'),TMPDIR=str(folder/'tmp'));chosen=list(sources)
        if mutation:
            old,new=mutation;text=sources[1].read_text(encoding='utf-8');require(text.count(old)==1,'unique OPL mutation');mutant=folder/sources[1].name;mutant.write_text(text.replace(old,new),encoding='utf-8');chosen[1]=mutant
        print('RUN OPL ALIGNMENT',name,flush=True)
        commands=[([ROOT/'work/toolchain/ucrt64/bin/verilator_bin.exe','--cc','--exe','--main','--timing','--assert','-Wno-fatal','--top-module','sb_opl_alignment_tb','--Mdir','obj_dir','-I'+str(ROOT/'rtl/analog'),'-CFLAGS','-std=c++20 -D_GLIBCXX_USE_CXX11_ABI=0',f'-GCLOCK_HZ={clock}',f'-GOUTPUT_HZ={rate}',f'-GBAD_TAG={bad_tag}']+external+chosen,'compile.log'),
            (['C:/msys64/ucrt64/bin/mingw32-make.exe','-C','obj_dir','-f','Vsb_opl_alignment_tb.mk','-j2'],'build.log'),([folder/'obj_dir/Vsb_opl_alignment_tb.exe'],'simulation.log')]
        for cmd,logname in commands:
            with (folder/logname).open('w') as log:code=subprocess.run([str(x) for x in cmd],cwd=folder,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
            if rejection and name!='negative-duration' and logname=='simulation.log':require(code!=0 and rejection in (folder/logname).read_text(),'specific alignment rejection')
            else:require(code==0,(folder/logname).read_text()[-5000:])
            if logname=='build.log':remove_compiler_cache(folder)
        if rejection:
            if name=='negative-duration':
                try:analyze(folder,clock,rate)
                except RuntimeError as exc:
                    require(str(exc)==rejection,'specific duration rejection');(folder/'analysis.log').write_text(str(exc)+'\n',encoding='utf-8')
                else:raise RuntimeError('duration negative must fail')
            run=dict(name=name,result='rejected',assertion=rejection,bad_tag=bad_tag,mutant_sha256=sha(mutant) if mutation else None)
        else:
            data=analyze(folder,clock,rate);run=dict(name=name,result='pass',clock_hz=clock,rate=rate,analysis=data);print('PASS OPL ALIGNMENT',name,data,flush=True)
        run['artifact_hashes']={n:sha(folder/n) for n in ('events.csv','fast.csv','sum.csv','branches.csv','markers.csv','native.csv','compile.log','simulation.log','analysis.log') if (folder/n).exists()};runs.append(run)
        (out/'checkpoint.json').write_text(json.dumps(dict(source_hashes=before,external_context=context,runs=runs),indent=2)+'\n',encoding='utf-8')
    require(before=={f.relative_to(ROOT).as_posix():sha(f) for f in tracked},'local source identities')
    _,after=inspect_context();require(after==context,'external context unchanged')
    (out/'result.json').write_text(json.dumps(dict(result='pass',source_hashes=before,external_context=context,model_crosscheck=check,runs=runs,
        dsp_source='synthetic already-filtered tagged test contribution; no firmware or real DSP DAC chain',
        integrated_in_card=False,board_test=False,firmware_used=False),indent=2)+'\n',encoding='utf-8')
if __name__=='__main__':main()
