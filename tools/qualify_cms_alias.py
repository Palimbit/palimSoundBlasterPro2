#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Qualify an alias counterexample using unchanged native CMS and audio RTL."""
import argparse,bisect,csv,json,os,subprocess
from pathlib import Path
from qualify_card import ROOT,sha,require
from build_cleanup import remove_compiler_cache
from mixer_model import Model
from qualify_audio_aperture import rows
import cms_alias_model as spectral

def analyze(folder,clock,rate):
    events=rows(folder/'events.csv');averages=rows(folder/'averages.csv');actual=rows(folder/'trace.csv')
    require(len(averages)==len(actual)==16384 and events[0]['cycle']==1,'complete native experiment')
    starts=[r['cycle'] for r in events];prefix=[0]
    for a,b in zip(events,events[1:]):prefix.append(prefix[-1]+a['left']*(b['cycle']-a['cycle']))
    def integral(t):
        if t==0:return 0
        i=bisect.bisect_right(starts,t)-1;return prefix[i]+events[i]['left']*(t-starts[i]+1)
    model=Model(rate,True);values=[]
    for i,(ap,r) in enumerate(zip(averages,actual)):
        start=(i*clock+rate-1)//rate;end=((i+1)*clock+rate-1)//rate;n=end-start
        area=integral(end)-integral(start);q,rem=divmod(abs(area),n);expected=(-1 if area<0 else 1)*(q+(2*rem>=n))
        require(ap['left']==expected and ap['right']==0 and ap['window_cycles']==n,'native aperture event integral mismatch')
        require(ap['index']==r['index']==i and (r['input_l'],r['input_r'])==(ap['left'],ap['right']),'native source window alignment')
        state,clipped=model.tick((0,0,expected,0))
        require(not clipped and (r['left'],r['right'])==(state[5],state[6]),'native mixer integer mismatch')
        values.append(r['left']/(1<<28))
    return dict(windows=len(actual),source_transitions=len(events)-1,exact_aperture_match=True,exact_mixer_match=True,
        spectrum=spectral.fit_harmonics(values,rate,clock))

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--negative-controls',action='store_true');p.add_argument('--clocks',nargs='+',type=int,default=[50000000,28125000]);p.add_argument('--rates',nargs='+',type=int,default=[192000,384000]);a=p.parse_args()
    out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'local output');out.mkdir(parents=True,exist_ok=False)
    names=['rtl/card/sb_cms_pair.sv','reference/saa1099/saa1099.sv','rtl/analog/sb_audio_aperture.sv','rtl/analog/sb_mixer_equiv.sv','rtl/analog/sb_mixer_equiv_coeffs.svh','tests/sb_cms_alias_tb.sv',
        'tools/cms_alias_model.py','tools/mixer_model.py','tools/dac_switched_model.py','tools/qualify_card.py','tools/build_cleanup.py','tools/qualify_audio_aperture.py']
    tracked=[ROOT/n for n in names]+[Path(__file__)];before={f.relative_to(ROOT).as_posix():sha(f) for f in tracked}
    dep=json.loads((ROOT/'docs/cms-dependency.json').read_text(encoding='utf-8'));require(sha(ROOT/'reference/saa1099/saa1099.sv')==dep['files']['saa1099.sv'],'pinned native CMS intact')
    (out/'inputs.json').write_text(json.dumps(dict(source_hashes=before),indent=2)+'\n',encoding='utf-8')
    cross=spectral.crosscheck();table,sweep=spectral.sweep()
    with (out/'spectral-sweep.csv').open('w',newline='',encoding='utf-8') as f:
        writer=csv.DictWriter(f,fieldnames=list(table[0]));writer.writeheader();writer.writerows(table)
    numerical_controls=[]
    if a.negative_controls:
        original=spectral.responses
        for name in ('negative-hz-radians','negative-continuous-as-discrete'):
            def mutant(frequency,rate):
                analog,digital,aperture=original(frequency,rate)
                if name=='negative-hz-radians':
                    poles,residues,_,_=spectral.components(rate)
                    analog=spectral.np.sum(residues/(1j*spectral.np.asarray(frequency)[...,None]-poles),axis=-1)
                else:digital=analog
                return analog,digital,aperture
            spectral.responses=mutant
            try:spectral.crosscheck()
            except RuntimeError as exc:
                require(str(exc)=='independent analog impedance and full-state ZOH crosscheck','specific model control')
                numerical_controls.append(dict(name=name,result='rejected',assertion=str(exc)))
            else:raise RuntimeError('model negative must fail')
            finally:spectral.responses=original
    env=os.environ.copy();env['PATH']='C:/msys64/ucrt64/bin;C:/msys64/usr/bin;'+env['PATH'];env['VERILATOR_ROOT']=(ROOT/'work/toolchain/ucrt64/share/verilator').as_posix()
    env['OPENBLAS_NUM_THREADS']='2'
    cases=[(f'{c}-{r}',c,r,7159090,0,None) for c in a.clocks for r in a.rates]
    if a.negative_controls:cases += [('negative-bypass',50000000,192000,7159090,1,'native mixer integer mismatch'),('negative-cms-clock',50000000,192000,8000000,0,'CMS public tone cadence')]
    sources=[ROOT/n for n in names[:4]]+[ROOT/'tests/sb_cms_alias_tb.sv'];runs=[]
    for name,clock,rate,cms_hz,bypass,rejection in cases:
        folder=out/name;folder.mkdir();(folder/'tmp').mkdir();env.update(TEMP=str(folder/'tmp'),TMP=str(folder/'tmp'),TMPDIR=str(folder/'tmp'))
        print('RUN NATIVE CMS ALIAS',name,flush=True)
        commands=[([ROOT/'work/toolchain/ucrt64/bin/verilator_bin.exe','--cc','--exe','--main','--timing','--assert','-Wno-fatal','--top-module','sb_cms_alias_tb','--Mdir','obj_dir','-I'+str(ROOT/'rtl/analog'),'-CFLAGS','-std=c++20 -D_GLIBCXX_USE_CXX11_ABI=0',f'-GCLOCK_HZ={clock}',f'-GSAMPLE_HZ={rate}',f'-GCMS_HZ={cms_hz}',f'-GBYPASS={bypass}']+sources,'compile.log'),
            (['C:/msys64/ucrt64/bin/mingw32-make.exe','-C','obj_dir','-f','Vsb_cms_alias_tb.mk','-j2'],'build.log'),([folder/'obj_dir/Vsb_cms_alias_tb.exe'],'simulation.log')]
        for cmd,logname in commands:
            with (folder/logname).open('w') as log:code=subprocess.run([str(v) for v in cmd],cwd=folder,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
            if name=='negative-cms-clock' and logname=='simulation.log':require(code!=0 and rejection in (folder/logname).read_text(),'specific native clock rejection')
            else:require(code==0,(folder/logname).read_text()[-6000:])
            if logname=='build.log':remove_compiler_cache(folder)
        if rejection:
            if name=='negative-bypass':
                try:analyze(folder,clock,rate)
                except RuntimeError as exc:
                    require(str(exc)==rejection,'specific mixer bypass rejection');(folder/'analysis.log').write_text(str(exc)+'\n',encoding='utf-8')
                else:raise RuntimeError('bypass must fail')
            run=dict(name=name,result='rejected',assertion=rejection)
        else:
            analysis=analyze(folder,clock,rate);print('PASS NATIVE CMS ALIAS',name,analysis,flush=True);run=dict(name=name,result='pass',clock_hz=clock,rate=rate,analysis=analysis)
        run.update(cms_hz=cms_hz,bypass=bypass,artifact_hashes={n:sha(folder/n) for n in ('events.csv','averages.csv','trace.csv','compile.log','simulation.log','analysis.log') if (folder/n).exists()});runs.append(run)
        (out/'checkpoint.json').write_text(json.dumps(dict(source_hashes=before,crosscheck=cross,sweep=sweep,runs=runs),indent=2)+'\n',encoding='utf-8')
    require(before=={f.relative_to(ROOT).as_posix():sha(f) for f in tracked},'measured sources unchanged')
    result=dict(result='pass',source_hashes=before,crosscheck=cross,sweep=sweep,spectral_sweep_sha256=sha(out/'spectral-sweep.csv'),
        numerical_controls=numerical_controls,runs=runs,engineering_line_limit_db=-80,proposed_average_then_mixer_accepted=False,
        scope='isolated unchanged CMS/aperture/mixer experiment and linear spectral counterexample; no hardware measurement, complete chain or amplitude calibration',
        rtl_changed=False,area_rerun=False,board_test=False,firmware_used=False)
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
if __name__=='__main__':main()
