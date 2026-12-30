#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Private variable-input SAR and ISA capture DMA qualification, no ROM release."""
import argparse,csv,json,os,shutil,subprocess
from pathlib import Path
from qualify_card import ROOT,sha,require
from firmware_identity import load_hex
from build_cleanup import remove_compiler_cache

def rows(path):
    with path.open() as f:return [{k:(v if k=='event' else int(v)) for k,v in r.items()} for r in csv.DictReader(f)]

def analyze(folder,clock,smoke=False,*,sample_hold=False):
    trace=rows(folder/'trace.csv');cases=[]
    for case in (0,1,2,3,4,10,11,12,13,14,15,16,17):
        events=[r for r in trace if r['case']==case];require(events[0]['event']=='begin' and events[-1]['event']=='end','bounded ADC case')
        prefix=0;decisions=[];pending=[];conversions=[];consumed=[];irqs=[]
        for r in events:
            if r['event']=='compare':
                elapsed=r['cycle']-1-events[0]['cycle']
                if r['wave']==1:
                    phase=(elapsed//(clock//2000000))%512;require(r['value']==(phase if phase<256 else 511-phase),'independent triangle stimulus')
                elif r['wave']==2:require(r['value']==(255 if (elapsed//(clock//700000))%2 else 0),'independent alternating stimulus')
                elif r['wave']==3:require(r['value']==r['aux'],'equality feedback stimulus')
                elif r['wave']==4:require(r['value']==max(0,r['aux']-1),'below-trial feedback stimulus')
                require(len(decisions)<8,'eight SAR comparisons before result')
                trial=prefix|(128>>len(decisions));require(r['aux']==trial,'SAR trial sequence')
                if r['value']>=trial:prefix=trial
                decisions.append(r)
            elif r['event']=='converted':
                require(len(decisions)==8,'complete eight-decision SAR result')
                predicted=decisions[0]['value'] if sample_hold else prefix
                require(r['value']==predicted,'sample-hold assumption' if sample_hold else 'SAR result from sampled comparisons')
                item=dict(value=r['value'],cycle=r['cycle'],first_cycle=decisions[0]['cycle'],last_cycle=decisions[-1]['cycle'],
                    first_input=decisions[0]['value'],last_input=decisions[-1]['value'],input_min=min(d['value'] for d in decisions),input_max=max(d['value'] for d in decisions))
                conversions.append(item);pending.append(item);prefix=0;decisions=[]
            elif r['event'] in ('host','dma'):
                require(bool(pending),'ADC read has preceding conversion');item=pending.pop(0)
                require(r['value']==item['value'],'DMA transport preserves converted byte' if r['event']=='dma' else 'host transport preserves converted byte');consumed.append(r)
            elif r['event']=='irq':irqs.append(r)
        count={0:8 if smoke else 256,1:4 if smoke else 64,2:4 if smoke else 64,3:4,4:4,10:8 if smoke else 257,11:8 if smoke else 64,12:9 if smoke else 51,13:8 if smoke else 64,14:9 if smoke else 51,15:1,16:0,17:1}[case]
        require(len(consumed)==count,'exact requested ADC sample count')
        require(len(pending)<=1 and (case in (12,14,16) or (not pending and not decisions)),'bounded auto-init or reset-aborted prefetch only')
        require(len(irqs)==(3 if case in (12,14) else 1 if case in (10,11,13,15) else 0),'IRQ once per captured block')
        if case==0 and not smoke:require({r['value'] for r in consumed}==set(range(256)),'all direct held input codes')
        if case==10 and not smoke:require({r['value'] for r in consumed}==set(range(256)),'all codes through 257-byte DMA block')
        if case==16:require(len(pending)==1 and pending[0]['value']==255,'one ungranted converted byte reset-aborted')
        if case==3:require(all(r['value']==255 for r in consumed),'strict comparator equality boundary')
        if case==4:require(all(r['value']==0 for r in consumed),'below-trial comparator boundary')
        varied=sum(c['input_min']!=c['input_max'] for c in conversions)
        if case in (1,2,11,12,13,14):require(varied>0,'input changes during conversion')
        cases.append(dict(case=case,read_samples=len(consumed),conversions=len(conversions),comparisons=sum(r['event']=='compare' for r in events),irq_blocks=len(irqs),
            changing_input_conversions=varied,results_different_from_first_input=sum(c['value']!=c['first_input'] for c in conversions),
            results_different_from_last_input=sum(c['value']!=c['last_input'] for c in conversions),pending_converted_at_end=len(pending),partial_comparisons_at_end=len(decisions),
            minimum_comparison_span_cycles=min(c['last_cycle']-c['first_cycle'] for c in conversions),maximum_comparison_span_cycles=max(c['last_cycle']-c['first_cycle'] for c in conversions),
            reads_with_input_different=sum(r['value']!=r['aux'] for r in consumed),
            output_min=min(r['value'] for r in consumed) if consumed else None,output_max=max(r['value'] for r in consumed) if consumed else None))
    return dict(cases=cases,total_read_samples=sum(c['read_samples'] for c in cases),total_comparisons=sum(c['comparisons'] for c in cases),
        sar_oracle='Independent eight-step unsigned successive approximation, accepts a bit iff sampled input >= trial. Each consumed P2.5 decision checked against prefix|mask.',
        transport_exact=True,physical_sample_hold=False,scope='Pinned firmware in JT8051 and ideal comparator; no microphone filtering, AGC, analog settling or physical timing certification.')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--probe',action='store_true');p.add_argument('--negative-controls',action='store_true');a=p.parse_args()
    out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'local output');out.mkdir(parents=True,exist_ok=False)
    deps=ROOT/'build/mcu-deps';manifest=json.loads((deps/'manifest.json').read_text());ref=ROOT/'reference/jtcores'
    require(manifest['commit']=='f64dbe2fd4a93df954d74248bf65b4abe8d97a57' and not manifest['core_modified'],'pinned unchanged JT8051')
    for name,digest in manifest['sources'].items():require(sha(ref/name)==digest,'JT8051 source identity')
    for name,digest in manifest['generated'].items():require(sha(deps/name)==digest,'generated MCU identity')
    sources=sorted((ref/'modules/jt8051/hdl').glob('*.v'))+sorted((ROOT/'rtl/card').glob('*.sv'))+[ROOT/'rtl/mcu/sb_mcu_iram.sv',ROOT/'rtl/sb_dsp.sv',ROOT/'reference/saa1099/saa1099.sv',ROOT/'tests/sb_adc_dynamic_tb.sv']
    tracked=sources+[Path(__file__)]+[ROOT/'tools'/n for n in ('qualify_card.py','firmware_identity.py','build_cleanup.py','low_disk_make.mk')]
    before={f.relative_to(ROOT).as_posix():sha(f) for f in tracked}
    firmware={'creative':(ROOT/'work/firmware-compare/sbv202.hex',2),'anchor':(ROOT/'reference/snark-barker/firmware/sb.hex',1)};rom_hashes={n:sha(f) for n,(f,_) in firmware.items()}
    require(rom_hashes==dict(creative='993ff1e228433339b7f239cd8d147dfa9a258f73e4167bd6b9d3cf70a4693635',anchor='2174ce7def44c6db44f81855e4332d05fb635b6ec55c1bad2ac688ce532ef29d'),'identified private firmware')
    env=os.environ.copy();env['PATH']='C:/msys64/ucrt64/bin;C:/msys64/usr/bin;'+env['PATH'];env['VERILATOR_ROOT']=(ROOT/'work/toolchain/ucrt64/share/verilator').as_posix();env['MAKEFILES']=(ROOT/'tools/low_disk_make.mk').as_posix()
    binaries=[ROOT/'work/toolchain/ucrt64/bin/verilator_bin.exe',Path('C:/msys64/ucrt64/bin/mingw32-make.exe')];tools={str(f):sha(f) for f in binaries}
    (out/'inputs.json').write_text(json.dumps(dict(source_hashes=before,jt8051=manifest,firmware_hashes=rom_hashes,tools=tools,build_makefiles='tools/low_disk_make.mk'),indent=2)+'\n',encoding='utf-8')
    cases=[(str(c),c,None,None) for c in ((50000000,) if a.probe else (50000000,28125000))]
    if a.negative_controls:cases += [('negative-comparator',50000000,('rtl/card/sb_card_mcu.sv','adc_sample<p1','adc_sample<=p1'),'ADC equality accepts trial bit'),('negative-duplex',50000000,('rtl/card/sb_card_bridge.sv','wire dma_input=dma_transfer && !dma_from_device;','wire dma_input=dma_transfer;'),'DMA capture leaves host command mailbox empty')]
    runs=[];negative=[]
    for name,clock,mutation,rejection in cases:
        compiled=out/('compile-'+name);compiled.mkdir();(compiled/'tmp').mkdir();env.update(TEMP=str(compiled/'tmp'),TMP=str(compiled/'tmp'),TMPDIR=str(compiled/'tmp'));selected=list(sources);mutant=None
        for n in manifest['generated']:shutil.copy2(deps/n,compiled/n)
        if mutation:
            source=ROOT/mutation[0];data=source.read_text();require(data.count(mutation[1])==1,'unique ADC mutation');mutant=compiled/source.name;mutant.write_text(data.replace(mutation[1],mutation[2]));selected[selected.index(source)]=mutant
        print('COMPILE ADC',name,flush=True)
        commands=(([binaries[0],'--cc','--exe','--main','--timing','--assert','-DSIMULATION','-Wno-fatal','--top-module','sb_adc_dynamic_tb','--Mdir','obj_dir','-I'+compiled.as_posix(),'-CFLAGS','-std=c++20 -D_GLIBCXX_USE_CXX11_ABI=0',f'-GCLOCK_HZ={clock}']+selected,'compile.log'),([binaries[1],'-C','obj_dir','-f','Vsb_adc_dynamic_tb.mk','-j2'],'build.log'))
        for cmd,logname in commands:
            with (compiled/logname).open('w') as log:code=subprocess.run(list(map(str,cmd)),cwd=compiled,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
            require(code==0,(compiled/logname).read_text()[-6000:])
        remove_compiler_cache(compiled)
        for profile in (('creative',) if rejection else ('creative','anchor')):
            folder=out/(profile+'-'+name);folder.mkdir();rom,minor=firmware[profile];image=load_hex(rom)
            (folder/'program.mem').write_text(''.join(f'{image.get(i,255):02x}\n' for i in range(4096)));shutil.copy2(deps/'jt8051.uc',folder/'jt8051.uc');print('RUN ADC',folder.name,flush=True)
            with (folder/'simulation.log').open('w') as log:code=subprocess.run([str(compiled/'obj_dir/Vsb_adc_dynamic_tb.exe'),f'+MINOR={minor}',f'+SMOKE={int(a.probe)}',f'+BOUNDARY_ONLY={int(name=="negative-comparator")}'],cwd=folder,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
            log=(folder/'simulation.log').read_text()
            if rejection:require(code!=0 and rejection in log,'specific ADC mutation rejection: '+log[-2000:]);analysis=None
            else:
                require(code==0 and 'PASS ADC DYNAMIC' in log,log[-5000:])
                if rejection:
                    try:analyze(folder,clock,a.probe)
                    except RuntimeError as exc:require(str(exc)==rejection,'specific comparator rejection: '+str(exc));analysis=None
                    else:raise RuntimeError('ADC negative must fail')
                else:analysis=analyze(folder,clock,a.probe)
            item=dict(name=folder.name,result='rejected' if rejection else 'pass',clock_hz=clock,profile=profile,assertion=rejection,analysis=analysis,mutant_sha256=sha(mutant) if mutant else None,artifact_hashes={f.name:sha(f) for f in folder.iterdir() if f.suffix in ('.csv','.log')})
            (negative if rejection else runs).append(item);(out/'checkpoint.json').write_text(json.dumps(dict(source_hashes=before,runs=runs,negative_controls=negative),indent=2)+'\n',encoding='utf-8');print('PASS ADC CASE',folder.name,flush=True)
    if a.negative_controls:
        first=out/'creative-50000000'
        try:analyze(first,50000000,a.probe,sample_hold=True)
        except RuntimeError as exc:require(str(exc)=='sample-hold assumption','specific false sample-hold rejection');negative.append(dict(name='false-sample-hold',result='rejected',assertion=str(exc)))
        else:raise RuntimeError('sample-hold negative must fail')
    require(before=={f.relative_to(ROOT).as_posix():sha(f) for f in tracked} and rom_hashes=={n:sha(f) for n,(f,_) in firmware.items()},'ADC sources and private firmware unchanged')
    require(tools=={str(f):sha(f) for f in binaries},'ADC tool identities')
    (out/'result.json').write_text(json.dumps(dict(result='pass',probe=a.probe,source_hashes=before,jt8051=manifest,firmware_hashes=rom_hashes,firmware_distributed=False,tools=tools,runs=runs,negative_controls=negative,rtl_changed=False,board_test=False,fitter_run=False),indent=2)+'\n',encoding='utf-8');print('PASS ADC DYNAMIC SUITE',flush=True)
if __name__=='__main__':main()
