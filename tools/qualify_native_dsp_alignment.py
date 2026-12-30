#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Local two-firmware DSP DAC + read-only native OPL/CMS alignment test."""
import argparse,json,os,shutil,subprocess
from pathlib import Path
from qualify_card import ROOT,sha,require
from firmware_identity import load_hex
from opl_context import inspect_context
from qualify_audio_aperture import rows
from build_cleanup import remove_compiler_cache
from dsp_event_model import Model,segments,crosscheck,emit,FAST_HZ,np
from cms_prefilter_model import experiment
from opl_prefilter_model import Model as OplModel


def analyze(path,clock,rate):
    events=rows(path/'events.csv');jobs=rows(path/'jobs.csv');dsp=rows(path/'dsp.csv');branches=rows(path/'branches.csv');sums=rows(path/'sum.csv');markers=rows(path/'markers.csv');fast=rows(path/'fast.csv')
    require(len(sums)==len(dsp)==len(branches)==16384 and [m['stage'] for m in markers]==list(range(8)),'complete native audio frames and stages')
    dma=rows(path/'dma.csv');require(len(dma)==128 and all(d['index']==i and d['code']==(i*73+19)%256 for i,d in enumerate(dma)),'each native DMA byte reaches DAC')
    changes=[events[0]]
    for e in events[1:]:
        if (e['code'],e['mute'])!=(changes[-1]['code'],changes[-1]['mute']):changes.append(e)
    require(len(changes)>140 and {e['mute'] for e in changes}=={0,1},'real DAC changes and mute')
    reference=list(segments(changes,clock,rate,16384));require(len(reference)<=len(jobs)<=len(reference)+5,'bounded trailing event work')
    integer=Model(clock,True);floating=Model(clock);outputs=[];worst=0.;errors=[];latencies=[]
    for expected,actual in zip(reference,jobs):
        require((actual['duration'],actual['code'],actual['mute'],bool(actual['publish']))==(expected['cycles'],expected['code'],expected['mute'],expected['publish']),'DSP event duration and source')
        integer.tick(expected['cycles'],expected['code'],expected['mute']);floating.tick(expected['cycles'],expected['code'],expected['mute'])
        require([actual['s0'],actual['s1'],actual['s2']]==integer.state,'DSP event integer states')
        worst=max(worst,max(abs(a/(1<<28)-b) for a,b in zip(integer.state,floating.state)))
        if expected['publish']:
            i=len(outputs);require(actual['tag']==i,'DSP publication tag');outputs.append(actual['s2']);errors.append(actual['s2']/(1<<28)-floating.state[2]);latencies.append(actual['cycle']-expected['end'])
            require((dsp[i]['tag'],dsp[i]['cycle'],dsp[i]['value'])==(i,actual['cycle'],actual['s2']),'DSP committed state is published')
    require(len(outputs)==16384 and worst<5e-6,'DSP fixed-point continuous reference tolerance')
    cms=[]
    for key in ('cms_l','cms_r'):
        r,_=experiment([dict(cycle=e['cycle'],left=e[key]) for e in events],clock,rate,16384);cms.append([round(x[2]*(1<<28)) for x in r])
    model=OplModel(clock,True);opl_outputs=[]
    for i,f in enumerate(fast[:16384*(FAST_HZ//rate)]):
        n=((i+1)*clock+FAST_HZ-1)//FAST_HZ-(i*clock+FAST_HZ-1)//FAST_HZ
        require(f['cycles']==n,'OPL duration retained');model.tick(f['input'],n);require([f['s0'],f['s1']]==model.state,'OPL states retained')
        if (i+1)%(FAST_HZ//rate)==0:opl_outputs.append(model.state[1])
    collector=[]
    for i,(b,s,d) in enumerate(zip(branches,sums,dsp)):
        end=((i+1)*clock+rate-1)//rate
        require(b['index']==i and b['cycle']==end+25 and (b['opl'],b['cms_l'],b['cms_r'])==(opl_outputs[i],cms[0][i],cms[1][i]),'OPL CMS common frame retained')
        require(s['tag']==i and s['cycle']==max(b['cycle'],d['cycle'])+2,'native join frame and publication latency')
        require((s['left'],s['right'])==(d['value']+b['opl']+b['cms_l'],d['value']+b['opl']+b['cms_r']),'native three-source sum')
        collector.append(s['cycle']-end)
    # The command reset inside the running epoch must not restart front-end tags or capacitor states.
    reset_cycle=markers[6]['cycle'];after=[s for s in sums if s['cycle']>=reset_cycle]
    require(after and after[0]['tag']>=markers[6]['frame']-1 and max(abs(s['left']-s['right']) for s in after)>1000,'warm DSP reset preserves audio epoch and stereo sources')
    return dict(frames=16384,event_jobs=len(reference),dac_level_changes=len(changes)-1,exact_event_intervals=True,exact_three_states=True,exact_sum=True,
        dsp_latency_cycles=[min(latencies),max(latencies)],collector_latency_cycles=[min(collector),max(collector)],
        continuous_state_max_error_volts=worst,continuous_output_max_error_volts=float(np.max(np.abs(errors))),continuous_output_rms_error_volts=float(np.sqrt(np.mean(np.array(errors)**2))),
        warm_dsp_reset_in_epoch=True,pcm_dma_bytes=128,scope='real JT8051 P1/P2.0 and local firmware; ideal DAC/filter/mute/mix; OPL/CMS engineering amplitude scales; output volume/FIR/PCM excluded')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--negative-controls',action='store_true')
    p.add_argument('--clocks',type=int,nargs='+',default=[50000000,28125000]);p.add_argument('--rates',type=int,nargs='+',default=[192000,384000]);p.add_argument('--profiles',nargs='+',choices=['creative','anchor'],default=['creative','anchor']);a=p.parse_args()
    out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'local output');out.mkdir(parents=True,exist_ok=False)
    external,context=inspect_context();deps=ROOT/'build/mcu-deps';manifest=json.loads((deps/'manifest.json').read_text());ref=ROOT/'reference/jtcores'
    require(manifest['commit']=='f64dbe2fd4a93df954d74248bf65b4abe8d97a57' and not manifest['core_modified'],'pinned unchanged JT8051')
    for name,digest in manifest['sources'].items():require(sha(ref/name)==digest,'JT source '+name)
    for name,digest in manifest['generated'].items():require(sha(deps/name)==digest,'generated JT source '+name)
    names=['rtl/analog/sb_dsp_event_filter.sv','rtl/analog/sb_audio_fast_aperture.sv','rtl/analog/sb_opl_prefilter.sv','rtl/analog/sb_cms_prefilter.sv','rtl/analog/sb_audio_frame_sum.sv','rtl/card/sb_cms_pair.sv','rtl/card/sb_card_mcu.sv','rtl/card/sb_card_bridge.sv','rtl/mcu/sb_mcu_iram.sv','reference/saa1099/saa1099.sv','tests/sb_native_dsp_alignment_tb.sv']
    sources=sorted((ref/'modules/jt8051/hdl').glob('*.v'))+[ROOT/n for n in names]
    tracked=sources+[ROOT/'rtl/analog'/n for n in ('sb_dsp_event_coeffs.svh','sb_opl_prefilter_coeffs.svh','sb_cms_prefilter_coeffs.svh')]+[ROOT/'tools'/n for n in ('dsp_event_model.py','qualify_card.py','firmware_identity.py','opl_context.py','qualify_audio_aperture.py','build_cleanup.py','cms_prefilter_model.py','opl_prefilter_model.py','mixer_model.py','dac_switched_model.py','dac_linear_model.py')]+[Path(__file__)]
    require((ROOT/'rtl/analog/sb_dsp_event_coeffs.svh').read_text(encoding='utf-8')==emit(),'derived DSP event coefficients')
    before={f.relative_to(ROOT).as_posix():sha(f) for f in tracked};check=crosscheck()
    firmware={'creative':(ROOT/'work/firmware-compare/sbv202.hex',2),'anchor':(ROOT/'reference/snark-barker/firmware/sb.hex',1)}
    rom_hashes={n:sha(f) for n,(f,_) in firmware.items()}
    require(rom_hashes==dict(creative='993ff1e228433339b7f239cd8d147dfa9a258f73e4167bd6b9d3cf70a4693635',anchor='2174ce7def44c6db44f81855e4332d05fb635b6ec55c1bad2ac688ce532ef29d'),'identified local firmware images')
    (out/'inputs.json').write_text(json.dumps(dict(source_hashes=before,external_context=context,jt8051=manifest,firmware_hashes=rom_hashes,model_crosscheck=check),indent=2)+'\n',encoding='utf-8')
    env=os.environ.copy();env['PATH']='C:/msys64/ucrt64/bin;C:/msys64/usr/bin;'+env['PATH'];env['VERILATOR_ROOT']=(ROOT/'work/toolchain/ucrt64/share/verilator').as_posix()
    cases=[(f'{c}-{r}',c,r,0,None,None) for c in a.clocks for r in a.rates]
    if a.negative_controls:cases += [('negative-tag',50000000,384000,1,None,'audio frame protocol'),
        ('negative-ignore-mute',50000000,384000,0,('coefficient(held_mute,duration,slot)',"coefficient(1'b0,duration,slot)"),'DSP event integer states'),
        ('negative-ignore-event',50000000,384000,0,('wire changed=dac_code!=previous_code || mute!=previous_mute;',"wire changed=1'b0;"),'bounded trailing event work')]
    runs=[]
    for name,clock,rate,bad_tag,mutation,rejection in cases:
        compiled=out/('compile-'+name);compiled.mkdir();(compiled/'tmp').mkdir();env.update(TEMP=str(compiled/'tmp'),TMP=str(compiled/'tmp'),TMPDIR=str(compiled/'tmp'));chosen=list(sources)
        for n in manifest['generated']:shutil.copy2(deps/n,compiled/n)
        mutant=None
        if mutation:
            source=ROOT/'rtl/analog/sb_dsp_event_filter.sv';text=source.read_text(encoding='utf-8');require(text.count(mutation[0])==1,'unique native mutation');mutant=compiled/source.name;mutant.write_text(text.replace(*mutation),encoding='utf-8');chosen[chosen.index(source)]=mutant
        print('COMPILE NATIVE DSP',name,flush=True)
        commands=[([ROOT/'work/toolchain/ucrt64/bin/verilator_bin.exe','--cc','--exe','--main','--timing','--assert','-DSIMULATION','-Wno-fatal','--top-module','sb_native_dsp_alignment_tb','--Mdir','obj_dir','-I'+str(ROOT/'rtl/analog'),'-I'+str(compiled),'-CFLAGS','-std=c++20 -D_GLIBCXX_USE_CXX11_ABI=0',f'-GCLOCK_HZ={clock}',f'-GOUTPUT_HZ={rate}',f'-GBAD_TAG={bad_tag}']+external+chosen,'compile.log'),
            (['C:/msys64/ucrt64/bin/mingw32-make.exe','-C','obj_dir','-f','Vsb_native_dsp_alignment_tb.mk','-j2'],'build.log')]
        for cmd,logname in commands:
            with (compiled/logname).open('w') as log:code=subprocess.run([str(x) for x in cmd],cwd=compiled,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
            require(code==0,(compiled/logname).read_text()[-6000:])
        remove_compiler_cache(compiled)
        for profile in (['creative'] if rejection else a.profiles):
            folder=out/(profile+'-'+name);folder.mkdir();rom,minor=firmware[profile];image=load_hex(rom)
            (folder/'program.mem').write_text(''.join(f'{image.get(i,255):02x}\n' for i in range(4096)));shutil.copy2(deps/'jt8051.uc',folder/'jt8051.uc')
            print('RUN NATIVE DSP',profile,name,flush=True)
            with (folder/'simulation.log').open('w') as log:code=subprocess.run([str(compiled/'obj_dir/Vsb_native_dsp_alignment_tb.exe'),f'+MINOR={minor}'],cwd=folder,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
            if name=='negative-tag':require(code!=0 and rejection in (folder/'simulation.log').read_text(),'specific tag rejection');analysis=None
            else:
                require(code==0,(folder/'simulation.log').read_text()[-6000:])
                if rejection:
                    try:analyze(folder,clock,rate)
                    except RuntimeError as exc:require(str(exc)==rejection,'specific native analysis rejection: '+str(exc));(folder/'analysis.log').write_text(str(exc)+'\n',encoding='utf-8')
                    else:raise RuntimeError('native negative must fail')
                    analysis=None
                else:analysis=analyze(folder,clock,rate);print('PASS NATIVE DSP',profile,name,analysis,flush=True)
            artifacts={f.name:sha(f) for f in folder.iterdir() if f.suffix in ('.csv','.log')}
            runs.append(dict(name=folder.name,compile_name=compiled.name,clock_hz=clock,rate=rate,profile=profile,result='rejected' if rejection else 'pass',assertion=rejection,analysis=analysis,
                mutant_sha256=sha(mutant) if mutant else None,artifact_hashes=artifacts))
            (out/'checkpoint.json').write_text(json.dumps(dict(source_hashes=before,runs=runs),indent=2)+'\n',encoding='utf-8')
    require(before=={f.relative_to(ROOT).as_posix():sha(f) for f in tracked} and rom_hashes=={n:sha(f) for n,(f,_) in firmware.items()},'all local sources and private firmware unchanged')
    _,after=inspect_context();require(after==context,'read-only external context')
    result=dict(result='pass',source_hashes=before,external_context=context,jt8051=manifest,firmware_hashes=rom_hashes,firmware_distributed=False,model_crosscheck=check,runs=runs,
        integrated_in_card=False,board_test=False,fitter_run=False,output_chain_complete=False)
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8');print('PASS NATIVE DSP SUITE',flush=True)
if __name__=='__main__':main()
