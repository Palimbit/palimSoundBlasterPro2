#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Private native audio-to-PCM chain qualification; firmware never distributed."""
import argparse,bisect,json,os,shutil,subprocess
from pathlib import Path
from qualify_card import ROOT,sha,require
from firmware_identity import load_hex
from opl_context import inspect_context
from qualify_audio_aperture import rows
from build_cleanup import remove_compiler_cache
from dsp_event_model import Model as DspModel,segments
from cms_prefilter_model import Model as CmsModel
from opl_prefilter_model import Model as OplModel
from audio_output_model import Model as OutputModel,crosscheck,emit,np,rounding
from audio_decimator_model import Model as FirModel
from prepare_audio_fine import emit as emit_fine
FAST=1536000

def analyze(path,clock,grid,pcm_hz):
    events=rows(path/'events.csv');jobs=rows(path/'jobs.csv');sums=rows(path/'sum.csv');fine=rows(path/'fine.csv');coarse=rows(path/'coarse.csv');fir=rows(path/'fir.csv');pcm=rows(path/'pcm.csv');dma=rows(path/'dma.csv');markers=rows(path/'markers.csv')
    ratio=FAST//grid;d=grid//pcm_hz;k=16384*ratio;count=16384//d;taps=48*d+1
    require(len(pcm)==len(fir)==count and k<=len(fine)<=len(sums)<=k+40,'chain coverage and bounded drain')
    require(len(dma)==128 and all(x['index']==i and x['code']==(i*73+19)%256 for i,x in enumerate(dma)),'native DMA reaches raw DAC')
    require([m['stage'] for m in markers]==list(range(8)) and {r['setting'] for r in fine}==set(range(4)),'native scenarios and all volume settings')
    changed=[events[0]]
    for e in events[1:]:
        if (e['code'],e['mute'])!=(changed[-1]['code'],changed[-1]['mute']):changed.append(e)
    reference=list(segments(changed,clock,FAST,k));require(len(reference)<=len(jobs),'complete DSP event jobs');dsp=DspModel(clock,True);dsp_values=[]
    for ref,job in zip(reference,jobs):
        require((job['duration'],job['code'],job['mute'],bool(job['publish']))==(ref['cycles'],ref['code'],ref['mute'],ref['publish']),'fine DSP events')
        dsp.tick(ref['cycles'],ref['code'],ref['mute']);require([job['s0'],job['s1'],job['s2']]==dsp.state,'fine DSP states')
        if ref['publish']:require(job['tag']==len(dsp_values),'fine DSP tag');dsp_values.append(dsp.state[2])
    starts=[e['cycle'] for e in events];prefix={key:[0] for key in ('opl','cms_l','cms_r')}
    for a,b in zip(events,events[1:]):
        for key in prefix:prefix[key].append(prefix[key][-1]+a[key]*(b['cycle']-a['cycle']))
    def integral(t,key):
        if not t:return 0
        i=bisect.bisect_right(starts,t)-1;return prefix[key][i]+events[i][key]*(t-starts[i]+1)
    opl=OplModel(clock,True);cms=[CmsModel(clock,True),CmsModel(clock,True)];out=[OutputModel(clock,True),OutputModel(clock,True)];floating=[OutputModel(clock),OutputModel(clock)]
    previous=0;worst_state=0.;worst_output=0.;err2=0.
    for i,(s,f) in enumerate(zip(sums[:k],fine[:k])):
        end=((i+1)*clock+FAST-1)//FAST;n=end-previous;means=[]
        for key in prefix:
            area=integral(end,key)-integral(previous,key);q,r=divmod(abs(area),n);means.append((-1 if area<0 else 1)*(q+(2*r>=n)))
        ov=opl.tick(means[0],n);cl=cms[0].tick(means[1],n);cr=cms[1].tick(means[2],n)
        require((s['tag'],s['cycle'],s['dsp'],s['opl'],s['cms_l'],s['cms_r'])==(i,end+27,dsp_values[i],ov,cl,cr),'fine sources and common timestamp')
        require((s['left'],s['right'])==(dsp_values[i]+ov+cl,dsp_values[i]+ov+cr),'fine sum exact')
        require(f['tag']==i and f['cycle']==end+41,'shared output timestamp')
        for side,key in enumerate(('left','right')):
            value=out[side].tick(s[key],n,f['setting']);yf=floating[side].tick(s[key]/(1<<28),n,f['setting'])
            require(f[key]==value and [f[('r' if side else 'l')+str(j)] for j in range(3)]==out[side].state,'shared output integer states')
            worst_state=max(worst_state,max(abs(a/(1<<36)-b) for a,b in zip(out[side].state,floating[side].state)))
            error=value/(1<<28)-yf;worst_output=max(worst_output,abs(error));err2+=error*error
        previous=end
    require(worst_state<5e-6 and worst_output<5e-6,'Q36 shared output numeric error')
    require(len(coarse)>=16384,'coarse input count');fir_model=FirModel(d);expected=[]
    for i,c in enumerate(coarse[:16384]):
        f=fine[(i+1)*ratio-1];require(c=={key:f[key] for key in ('tag','cycle','left','right')},'coarse output selection')
        y=fir_model.tick(c['left'],c['right'])
        if y is not None:
            require(not any(v[1] for v in y),'nominal FIR range');expected.append(tuple(v[0] for v in y))
    require(len(expected)==count,'export count')
    for i,(f,p,y) in enumerate(zip(fir,pcm,expected)):
        c=coarse[(i+1)*d-1];endtag=(i+1)*d*ratio-1
        require((f['tag'],f['cycle'],f['left'],f['right'])==(endtag,c['cycle']+taps+2,*y),'FIR arithmetic and latency')
        integers=[rounding(v,15) for v in y];clipped=any(v< -32768 or v>32767 for v in integers);integers=[max(-32768,min(32767,v)) for v in integers]
        require((p['frame'],p['tag'],p['cycle'],p['left'],p['right'],bool(p['clipped']))==(i,endtag,f['cycle']+1,*integers,clipped),'PCM scaling tags and latency')
    return dict(fine_frames=k,coarse_frames=16384,pcm_frames=count,dma_bytes=128,exact_native_sources=True,exact_shared_states=True,exact_fir=True,exact_pcm=True,
        output_state_max_error_volts=worst_state,output_max_error_volts=worst_output,output_rms_error_volts=(err2/(2*k))**.5,
        represented_close_to_pcm_cycles=taps+44,fir_group_delay_output_samples=24,all_volume_settings=True,warm_dsp_reset_preserves_audio_epoch=True)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--negative-controls',action='store_true')
    p.add_argument('--pcm-rates',type=int,nargs='+',default=[48000,96000]);p.add_argument('--clocks',type=int,nargs='+',default=[50000000,28125000]);p.add_argument('--rates',type=int,nargs='+',default=[192000,384000]);p.add_argument('--profiles',nargs='+',choices=['creative','anchor'],default=['creative','anchor']);a=p.parse_args()
    out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'local output');out.mkdir(parents=True,exist_ok=False)
    external,context=inspect_context();deps=ROOT/'build/mcu-deps';manifest=json.loads((deps/'manifest.json').read_text());ref=ROOT/'reference/jtcores'
    require(manifest['commit']=='f64dbe2fd4a93df954d74248bf65b4abe8d97a57' and not manifest['core_modified'],'pinned unchanged JT8051')
    for name,digest in manifest['sources'].items():require(sha(ref/name)==digest,'JT source '+name)
    for name,digest in manifest['generated'].items():require(sha(deps/name)==digest,'generated JT source '+name)
    names=['rtl/analog/sb_audio_chain.sv','rtl/analog/sb_audio_output.sv','rtl/analog/sb_audio_fine_sources.sv','rtl/analog/sb_audio_fast_aperture.sv','rtl/analog/sb_audio_frame_sum.sv','rtl/analog/sb_audio_decimator.sv','rtl/analog/sb_audio_normalize.sv','rtl/card/sb_cms_pair.sv','rtl/card/sb_card_mcu.sv','rtl/card/sb_card_bridge.sv','rtl/mcu/sb_mcu_iram.sv','reference/saa1099/saa1099.sv','tests/sb_audio_chain_tb.sv']
    sources=sorted((ref/'modules/jt8051/hdl').glob('*.v'))+[ROOT/n for n in names]
    tracked=sources+[ROOT/'rtl/analog'/n for n in ('sb_audio_output_coeffs.svh','sb_dsp_event_coeffs.svh','sb_opl_prefilter_coeffs.svh','sb_cms_prefilter_coeffs.svh','sb_audio_decimator_coeffs.svh')]+[ROOT/'tools'/n for n in ('audio_output_model.py','prepare_audio_fine.py','dsp_event_model.py','qualify_card.py','firmware_identity.py','opl_context.py','qualify_audio_aperture.py','build_cleanup.py','cms_prefilter_model.py','opl_prefilter_model.py','mixer_model.py','dac_switched_model.py','dac_linear_model.py','dac_volume_model.py','audio_decimator_model.py')]+[Path(__file__)]
    require((ROOT/'rtl/analog/sb_audio_output_coeffs.svh').read_text(encoding='utf-8')==emit(),'derived output coefficients')
    require((ROOT/'rtl/analog/sb_audio_fine_sources.sv').read_text(encoding='utf-8')==emit_fine(),'derived authored fine variants')
    before={f.relative_to(ROOT).as_posix():sha(f) for f in tracked};check=crosscheck()
    firmware={'creative':(ROOT/'work/firmware-compare/sbv202.hex',2),'anchor':(ROOT/'reference/snark-barker/firmware/sb.hex',1)}
    rom_hashes={n:sha(f) for n,(f,_) in firmware.items()}
    require(rom_hashes==dict(creative='993ff1e228433339b7f239cd8d147dfa9a258f73e4167bd6b9d3cf70a4693635',anchor='2174ce7def44c6db44f81855e4332d05fb635b6ec55c1bad2ac688ce532ef29d'),'identified local firmware images')
    (out/'inputs.json').write_text(json.dumps(dict(source_hashes=before,external_context=context,jt8051=manifest,firmware_hashes=rom_hashes,model_crosscheck=check),indent=2)+'\n',encoding='utf-8')
    env=os.environ.copy();env['PATH']='C:/msys64/ucrt64/bin;C:/msys64/usr/bin;'+env['PATH'];env['VERILATOR_ROOT']=(ROOT/'work/toolchain/ucrt64/share/verilator').as_posix()
    cases=[(f'{c}-{r}-{h}',c,r,h,None,None) for c in a.clocks for r in a.rates for h in a.pcm_rates]
    if a.negative_controls:cases += [('negative-foh',50000000,384000,48000,('old_l<=previous_l;','old_l<={source_left,8\'d0};'),'shared output integer states'),
        ('negative-capacitor',50000000,384000,48000,('state_l[i]<=next_l[i];','state_l[i]<=0;'),'shared output integer states'),
        ('negative-pcm-gain',50000000,384000,48000,('FS_POW=2','FS_POW=1'),'PCM scaling tags and latency')]
    runs=[]
    for name,clock,rate,pcm_rate,mutation,rejection in cases:
        compiled=out/('compile-'+name);compiled.mkdir();(compiled/'tmp').mkdir();env.update(TEMP=str(compiled/'tmp'),TMP=str(compiled/'tmp'),TMPDIR=str(compiled/'tmp'));chosen=list(sources)
        for n in manifest['generated']:shutil.copy2(deps/n,compiled/n)
        mutant=None
        if mutation:
            source=ROOT/('rtl/analog/sb_audio_chain.sv' if name=='negative-pcm-gain' else 'rtl/analog/sb_audio_output.sv');text=source.read_text(encoding='utf-8');require(text.count(mutation[0])==1,'unique native mutation');mutant=compiled/source.name;mutant.write_text(text.replace(*mutation),encoding='utf-8');chosen[chosen.index(source)]=mutant
        print('COMPILE AUDIO CHAIN',name,flush=True)
        commands=[([ROOT/'work/toolchain/ucrt64/bin/verilator_bin.exe','--cc','--exe','--main','--timing','--assert','-DSIMULATION','-Wno-fatal','--top-module','sb_audio_chain_tb','--Mdir','obj_dir','-I'+str(ROOT/'rtl/analog'),'-I'+str(compiled),'-CFLAGS','-std=c++20 -D_GLIBCXX_USE_CXX11_ABI=0',f'-GCLOCK_HZ={clock}',f'-GOUTPUT_HZ={rate}',f'-GPCM_HZ={pcm_rate}']+external+chosen,'compile.log'),
            (['C:/msys64/ucrt64/bin/mingw32-make.exe','-C','obj_dir','-f','Vsb_audio_chain_tb.mk','-j2'],'build.log')]
        for cmd,logname in commands:
            with (compiled/logname).open('w') as log:code=subprocess.run([str(x) for x in cmd],cwd=compiled,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
            require(code==0,(compiled/logname).read_text()[-6000:])
        remove_compiler_cache(compiled)
        for profile in (['creative'] if rejection else a.profiles):
            folder=out/(profile+'-'+name);folder.mkdir();rom,minor=firmware[profile];image=load_hex(rom)
            (folder/'program.mem').write_text(''.join(f'{image.get(i,255):02x}\n' for i in range(4096)));shutil.copy2(deps/'jt8051.uc',folder/'jt8051.uc')
            print('RUN AUDIO CHAIN',profile,name,flush=True)
            with (folder/'simulation.log').open('w') as log:code=subprocess.run([str(compiled/'obj_dir/Vsb_audio_chain_tb.exe'),f'+MINOR={minor}'],cwd=folder,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
            require(code==0,(folder/'simulation.log').read_text()[-6000:])
            if rejection:
                try:analyze(folder,clock,rate,pcm_rate)
                except RuntimeError as exc:require(str(exc)==rejection,'specific chain rejection: '+str(exc));(folder/'analysis.log').write_text(str(exc)+'\n',encoding='utf-8')
                else:raise RuntimeError('chain negative must fail')
                analysis=None
            else:analysis=analyze(folder,clock,rate,pcm_rate);print('PASS AUDIO CHAIN',profile,name,analysis,flush=True)
            artifacts={f.name:sha(f) for f in folder.iterdir() if f.suffix in ('.csv','.log')}
            runs.append(dict(name=folder.name,compile_name=compiled.name,clock_hz=clock,rate=rate,pcm_hz=pcm_rate,profile=profile,result='rejected' if rejection else 'pass',assertion=rejection,analysis=analysis,
                mutant_sha256=sha(mutant) if mutant else None,artifact_hashes=artifacts))
            (out/'checkpoint.json').write_text(json.dumps(dict(source_hashes=before,runs=runs),indent=2)+'\n',encoding='utf-8')
    require(before=={f.relative_to(ROOT).as_posix():sha(f) for f in tracked} and rom_hashes=={n:sha(f) for n,(f,_) in firmware.items()},'all local sources and private firmware unchanged')
    _,after=inspect_context();require(after==context,'read-only external context')
    result=dict(result='pass',source_hashes=before,external_context=context,jt8051=manifest,firmware_hashes=rom_hashes,firmware_distributed=False,model_crosscheck=check,runs=runs,
        integrated_in_card=False,board_test=False,fitter_run=False,output_chain_complete=True)
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8');print('PASS AUDIO CHAIN SUITE',flush=True)
if __name__=='__main__':main()
