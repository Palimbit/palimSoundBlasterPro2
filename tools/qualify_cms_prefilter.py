#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Qualify the fast CMS branch before reduction; no machine integration."""
import argparse,bisect,json,os,subprocess
from pathlib import Path
from qualify_card import ROOT,sha,require
from build_cleanup import remove_compiler_cache
from qualify_audio_aperture import rows
from cms_prefilter_model import FAST_HZ,Model,experiment,fit,emit,np

def analyze(folder,clock,rate,synthetic):
    events=rows(folder/'events.csv');fast=rows(folder/'fast.csv');outputs=rows(folder/'trace.csv')
    count={0:2048,1:256,2:256} if synthetic else {0:16384};ratio=FAST_HZ//rate;model_l=model_r=None;previous=None
    streams={};last_end={};samples={e:[] for e in count};max_error=0.0;max_current={}
    for epoch in count:
        data=[r for r in events if r['epoch']==epoch];starts=[r['cycle'] for r in data];require(starts[0]==1,'source initial interval');prefix=[[0],[0]]
        for a,b in zip(data,data[1:]):
            for c,k in enumerate(('left','right')):prefix[c].append(prefix[c][-1]+a[k]*(b['cycle']-a['cycle']))
        streams[epoch]=(data,starts,prefix);last_end[epoch]=0
    def integral(epoch,t,c):
        if t==0:return 0
        data,starts,prefix=streams[epoch];i=bisect.bisect_right(starts,t)-1
        return prefix[c][i]+data[i][('left','right')[c]]*(t-starts[i]+1)
    for r in fast:
        epoch=r['epoch'];i=r['index']
        if epoch!=previous:
            model_l=Model(clock,True);model_r=Model(clock,True);float_l=Model(clock);float_r=Model(clock);previous=epoch;current=0
        require(i==current,'fast sequential indexes');current+=1
        end=((i+1)*clock+FAST_HZ-1)//FAST_HZ;n=end-last_end[epoch]
        require(r['cycles']==n,'actual interval coefficient duration')
        means=[]
        for c in range(2):
            area=integral(epoch,end,c)-integral(epoch,last_end[epoch],c);q,rem=divmod(abs(area),n)
            means.append((-1 if area<0 else 1)*(q+(2*rem>=n)))
        require(means==[r['in_l'],r['in_r']],'fast aperture event integration mismatch');last_end[epoch]=end
        model_l.tick(means[0],n);model_r.tick(means[1],n);float_l.tick(means[0]/(1<<28),n);float_r.tick(means[1]/(1<<28),n)
        expected=model_l.state+model_r.state;actual=[r[k] for k in ('s0l','s1l','s2l','s0r','s1r','s2r')]
        require(actual==expected,'prefilter integer state mismatch')
        max_error=max(max_error,max(abs(a/(1<<28)-b) for a,b in zip(actual,float_l.state+float_r.state)))
        if (i+1)%ratio==0:samples[epoch].append((end,r['s2l'],r['s2r']))
        max_current[epoch]=current
    for epoch,total in count.items():require(len(samples[epoch])==total and max_current[epoch]==total*ratio,'complete fast and output epochs')
    actual_by_epoch={e:[] for e in count}
    for r in outputs:
        epoch=r['epoch'];i=len(actual_by_epoch[epoch]);end,l,rr=samples[epoch][i]
        require(r['index']==i and r['cycle']==end+25 and (r['left'],r['right'])==(l,rr),'prefilter output phase and data')
        if epoch>0:require(l==rr==0,'reset and disable remove prior state')
        actual_by_epoch[epoch].append(r)
    require(all(len(actual_by_epoch[e])==n for e,n in count.items()),'complete output traces')
    require(max_error<1e-6,'quantized branch within 1uV of same averaged-input float model')
    result=dict(output_samples=len(outputs),fast_samples=len(fast),exact_fast_mean=True,exact_six_states=True,
        integer_float_state_max_error_volts=max_error,epochs=count,output_latency_cycles=25)
    if not synthetic:
        continuous,details=experiment([dict(cycle=r['cycle'],left=r['left']) for r in events],clock,rate,16384)
        observed=np.array([r['left']/(1<<28) for r in outputs]);require(np.max(np.abs(observed-np.array([r[2] for r in continuous])))==0,'native output equals independent scheduling model')
        residual=observed[512:]-np.array([r[3] for r in continuous])[512:]
        spectrum=fit(observed,clock,rate);require(spectrum['line_db']< -80,'native alias line below provisional limit')
        result.update(spectrum=spectrum,continuous_reference=details,
            continuous_max_error_volts=float(np.max(np.abs(residual))),continuous_rms_error_volts=float(np.sqrt(np.mean(residual*residual))))
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--negative-controls',action='store_true')
    p.add_argument('--clocks',type=int,nargs='+',default=[50000000,28125000]);p.add_argument('--rates',type=int,nargs='+',default=[192000,384000]);a=p.parse_args()
    out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'local output');out.mkdir(parents=True,exist_ok=False)
    names=['rtl/card/sb_cms_pair.sv','reference/saa1099/saa1099.sv','rtl/analog/sb_audio_fast_aperture.sv','rtl/analog/sb_cms_prefilter.sv','tests/sb_cms_prefilter_tb.sv'];sources=[ROOT/n for n in names]
    tracked=sources+[ROOT/'rtl/analog/sb_cms_prefilter_coeffs.svh',Path(__file__)]+[ROOT/'tools'/n for n in ('cms_prefilter_model.py','cms_alias_model.py','mixer_model.py','dac_switched_model.py','qualify_card.py','qualify_audio_aperture.py','build_cleanup.py')]
    require((ROOT/'rtl/analog/sb_cms_prefilter_coeffs.svh').read_text(encoding='utf-8')==emit(),'generated exact-duration coefficients')
    dep=json.loads((ROOT/'docs/cms-dependency.json').read_text(encoding='utf-8'));require(sha(sources[1])==dep['files']['saa1099.sv'],'unmodified CMS')
    before={f.relative_to(ROOT).as_posix():sha(f) for f in tracked};(out/'inputs.json').write_text(json.dumps(dict(source_hashes=before),indent=2)+'\n',encoding='utf-8')
    env=os.environ.copy();env['PATH']='C:/msys64/ucrt64/bin;C:/msys64/usr/bin;'+env['PATH'];env['VERILATOR_ROOT']=(ROOT/'work/toolchain/ucrt64/share/verilator').as_posix()
    cases=[(f'native-{c}-{r}',c,r,0,None,None) for c in a.clocks for r in a.rates]
    cases += [(f'synthetic-{c}-384000',c,384000,1,None,None) for c in a.clocks]
    if a.negative_controls:cases += [('negative-snapshot',50000000,384000,1,(2,'dividend_l<=area_l[SW-1]?-area_l:area_l;',"dividend_l<=$unsigned(source_left[31]?-$signed(source_left):$signed(source_left))*(count+1'b1);\n                negative_l<=source_left[31];"),'fast aperture event integration mismatch'),
        ('negative-duration',50000000,384000,1,(3,'long_period<=fast_cycles==CLOCK_HZ/FAST_HZ+1;',"long_period<=1'b0;"),'actual interval coefficient duration'),
        ('negative-phase',50000000,384000,1,(3,'publish<=phase==RATIO-1;',"publish<=phase==RATIO-2;"),'reduced grid timestamp and latency')]
    runs=[]
    for name,clock,rate,synthetic,mutation,rejection in cases:
        folder=out/name;folder.mkdir();(folder/'tmp').mkdir();env.update(TEMP=str(folder/'tmp'),TMP=str(folder/'tmp'),TMPDIR=str(folder/'tmp'));selected=list(sources)
        if mutation:
            n,old,new=mutation;body=sources[n].read_text(encoding='utf-8');require(body.count(old)==1,'unique mutation');mutant=folder/sources[n].name;mutant.write_text(body.replace(old,new),encoding='utf-8');selected[n]=mutant
        print('RUN PREFILTER',name,flush=True)
        commands=[([ROOT/'work/toolchain/ucrt64/bin/verilator_bin.exe','--cc','--exe','--main','--timing','--assert','-Wno-fatal','--top-module','sb_cms_prefilter_tb','--Mdir','obj_dir','-I'+str(ROOT/'rtl/analog'),'-CFLAGS','-std=c++20 -D_GLIBCXX_USE_CXX11_ABI=0',f'-GCLOCK_HZ={clock}',f'-GOUTPUT_HZ={rate}',f'-GSYNTHETIC={synthetic}']+selected,'compile.log'),
            (['C:/msys64/ucrt64/bin/mingw32-make.exe','-C','obj_dir','-f','Vsb_cms_prefilter_tb.mk','-j2'],'build.log'),([folder/'obj_dir/Vsb_cms_prefilter_tb.exe'],'simulation.log')]
        for cmd,logname in commands:
            with (folder/logname).open('w') as log:code=subprocess.run([str(x) for x in cmd],cwd=folder,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
            if name=='negative-phase' and logname=='simulation.log':require(code!=0 and rejection in (folder/logname).read_text(),'specific phase negative')
            else:require(code==0,(folder/logname).read_text()[-5000:])
            if logname=='build.log':remove_compiler_cache(folder)
        if mutation:
            if name!='negative-phase':
                try:analyze(folder,clock,rate,synthetic)
                except RuntimeError as exc:
                    require(str(exc)==rejection,'specific arithmetic rejection');(folder/'analysis.log').write_text(str(exc)+'\n',encoding='utf-8')
                else:raise RuntimeError('negative must fail')
            run=dict(name=name,result='rejected',assertion=rejection,mutant_sha256=sha(mutant))
        else:
            analysis=analyze(folder,clock,rate,synthetic);print('PASS PREFILTER',name,analysis,flush=True);run=dict(name=name,result='pass',clock_hz=clock,rate=rate,synthetic=bool(synthetic),analysis=analysis)
        run['artifact_hashes']={n:sha(folder/n) for n in ('events.csv','fast.csv','trace.csv','compile.log','simulation.log','analysis.log') if (folder/n).exists()};runs.append(run)
        (out/'checkpoint.json').write_text(json.dumps(dict(source_hashes=before,runs=runs),indent=2)+'\n',encoding='utf-8')
    require(before=={f.relative_to(ROOT).as_posix():sha(f) for f in tracked},'sources unchanged')
    (out/'result.json').write_text(json.dumps(dict(result='pass',source_hashes=before,runs=runs,fast_hz=FAST_HZ,
        scope='isolated CMS branch; known native tone plus synthetic stress; not full-card fidelity or physical calibration',
        board_test=False,firmware_used=False),indent=2)+'\n',encoding='utf-8')
if __name__=='__main__':main()
