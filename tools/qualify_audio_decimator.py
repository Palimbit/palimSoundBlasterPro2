#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Qualify causal FIR, export cadence, alias rejection and history RAM contract."""
import argparse,csv,json,math,os,subprocess
from pathlib import Path
from qualify_card import ROOT,sha,require
from build_cleanup import remove_compiler_cache
from audio_decimator_model import Model,quantized,characterize,emit_coefficients
from dac_linear_model import sine_fit

def analyze(folder,input_hz,output_hz):
    d=input_hz//output_hz;expected=[];segments={};model=None;epoch=None;input_count=0;per_epoch={}
    with (folder/'inputs.csv').open(newline='') as stream:
        for raw in csv.DictReader(stream):
            row={k:int(v) for k,v in raw.items()}
            if row['epoch']!=epoch:model=Model(d);epoch=row['epoch'];per_epoch[epoch]=0
            require(row['index']==per_epoch[epoch],'sequential input index');per_epoch[epoch]+=1;input_count+=1
            segments[epoch,row['index']]=row['segment'];result=model.tick(row['left'],row['right'])
            if result is not None:expected.append((epoch,row['index'],result))
    actual=[];grouped={};clipped=0;epoch_indexes={}
    with (folder/'outputs.csv').open(newline='') as stream:
        for raw in csv.DictReader(stream):
            row={k:int(v) for k,v in raw.items()};actual.append(row)
    require(len(actual)==len(expected),'exact decimation count')
    for row,(epoch,index,result) in zip(actual,expected):
        require((row['epoch'],row['input_index'])==(epoch,index),'decimation phase and epoch')
        require(row['index']==epoch_indexes.get(epoch,0),'sequential output index');epoch_indexes[epoch]=row['index']+1
        require((row['left'],row['clip_l'])==tuple(map(int,result[0])) and (row['right'],row['clip_r'])==tuple(map(int,result[1])),'decimator integer reference mismatch')
        grouped.setdefault((epoch,segments[epoch,index]),[]).append(row);clipped+=row['clip_l']+row['clip_r']
    require(per_epoch=={0:48640,1:1024} and input_count==49664,'complete stimulus')
    require(all(r['left']==0 and r['right']==0 for r in grouped[1,9]),'reset masks dirty history')
    require((grouped[0,1][-1]['left'],grouped[0,1][-1]['right'])==(1<<28,-(1<<28)),'unity DC and signed paths')
    require(clipped>0,'deliberate FIR overshoot exercises numerical saturation')
    tones=[];h=quantized(d)
    for seg in range(2,7):
        f={2:1000,3:10000,4:3*output_hz//8,5:output_hz-1000,6:output_hz//2+2000}[seg]
        rows=grouped[0,seg][60:];alias=abs((f+output_hz/2)%output_hz-output_hz/2)
        gain=sine_fit([r['left']/(1<<28) for r in rows],alias,output_hz)/.5
        response=abs(sum(c*complex(math.cos(-2*math.pi*f*k/input_hz),math.sin(-2*math.pi*f*k/input_hz)) for k,c in enumerate(h))/(1<<30))
        require(abs(gain-response)<5e-7,'measured sine response matches separate complex FIR evaluation')
        if seg<5:require(abs(20*math.log10(gain))<.01,'passband gain')
        else:require(gain<.0001,'measured alias rejection exceeds 80dB')
        right_gain=sine_fit([r['right']/(1<<28) for r in rows],1000,output_hz)/.5
        require(abs(right_gain-1)<.001,'right channel keeps independent passband tone')
        tones.append(dict(input_hz=f,alias_hz=alias,gain=gain,expected_gain=response,db=20*math.log10(max(gain,1e-20)),right_gain=right_gain))
    return dict(input_samples=input_count,output_samples=len(actual),decimation=d,tones=tones,numerical_clip_events=clipped,
        reset_epoch_output_samples=epoch_indexes[1],dc_gain=1.0,exact_integer_match=True)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--negative-controls',action='store_true');p.add_argument('--clocks',type=int,nargs='+',default=[50000000,28125000]);p.add_argument('--input-rates',type=int,nargs='+',default=[192000,384000]);p.add_argument('--output-rates',type=int,nargs='+',default=[48000,96000]);a=p.parse_args()
    out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'local output');out.mkdir(parents=True,exist_ok=False)
    core=ROOT/'rtl/analog/sb_audio_decimator.sv';header=ROOT/'rtl/analog/sb_audio_decimator_coeffs.svh';sources=[core,ROOT/'tests/sb_audio_decimator_tb.sv']
    require(header.read_text(encoding='utf-8')==emit_coefficients(),'derived coefficient table')
    tracked=sources+[header,Path(__file__)]+[ROOT/'tools'/name for name in ('audio_decimator_model.py','dac_linear_model.py','qualify_card.py','build_cleanup.py')]
    before={p.relative_to(ROOT).as_posix():sha(p) for p in tracked};frequency=characterize()
    (out/'inputs.json').write_text(json.dumps(dict(source_hashes=before,frequency=frequency),indent=2)+'\n',encoding='utf-8')
    env=os.environ.copy();env['PATH']='C:/msys64/ucrt64/bin;C:/msys64/usr/bin;'+env['PATH'];env['VERILATOR_ROOT']=(ROOT/'work/toolchain/ucrt64/share/verilator').as_posix()
    cases=[(f'{c}-{i}-{o}',c,i,o,None,None) for c in a.clocks for i in a.input_rates for o in a.output_rates]
    if a.negative_controls:
        cases += [('negative-unfiltered',a.clocks[0],192000,48000,('coefficient(issue_index)',"(issue_index==0?32'sd1073741824:32'sd0)"),'decimator integer reference mismatch'),
            ('negative-unmasked-history',a.clocks[0],192000,48000,('pipe_use<=use_history;',"pipe_use<=1'b1;"),'consumed RAM read belongs to current reset epoch'),
            ('negative-phase',a.clocks[0],192000,48000,('if(phase==DECIMATION-1)begin','if(phase==DECIMATION-2)begin'),'one output per group with fixed MAC latency')]
    runs=[]
    for name,clock,input_hz,output_hz,mutation,rejection in cases:
        require(input_hz%output_hz==0 and input_hz//output_hz in (2,4,8),'supported rate ratio')
        folder=out/name;folder.mkdir();(folder/'tmp').mkdir();env.update(TEMP=str(folder/'tmp'),TMP=str(folder/'tmp'),TMPDIR=str(folder/'tmp'));selected=list(sources)
        if mutation:
            old,new=mutation;text=core.read_text(encoding='utf-8');require(text.count(old)==1,'mutation site');local=folder/core.name;local.write_text(text.replace(old,new),encoding='utf-8');selected[0]=local
        print('RUN DECIMATOR',name,flush=True)
        commands=[([ROOT/'work/toolchain/ucrt64/bin/verilator_bin.exe','--cc','--exe','--main','--timing','--assert','-Wno-fatal','--top-module','sb_audio_decimator_tb','--Mdir','obj_dir','-I'+str(header.parent),'-CFLAGS','-std=c++20 -D_GLIBCXX_USE_CXX11_ABI=0',f'-GCLOCK_HZ={clock}',f'-GINPUT_HZ={input_hz}',f'-GOUTPUT_HZ={output_hz}']+selected,'compile.log'),
            (['C:/msys64/ucrt64/bin/mingw32-make.exe','-C','obj_dir','-f','Vsb_audio_decimator_tb.mk','-j2'],'build.log'),([folder/'obj_dir/Vsb_audio_decimator_tb.exe'],'simulation.log')]
        for command,logname in commands:
            with (folder/logname).open('w') as log:code=subprocess.run([str(x) for x in command],cwd=folder,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
            if mutation and name!='negative-unfiltered' and logname=='simulation.log':require(code!=0 and rejection in (folder/logname).read_text(),'specific protocol negative rejection')
            else:require(code==0,(folder/logname).read_text()[-6000:])
            if logname=='build.log':remove_compiler_cache(folder)
        if name=='negative-unfiltered':
            try:analyze(folder,input_hz,output_hz)
            except RuntimeError as exc:
                require(str(exc)==rejection,'specific numerical rejection');(folder/'analysis.log').write_text(str(exc)+'\n',encoding='utf-8')
            else:raise RuntimeError('unfiltered negative must fail')
        if mutation:run=dict(name=name,result='rejected',assertion=rejection,mutant_sha256=sha(local),analysis_log_sha256=sha(folder/'analysis.log') if name=='negative-unfiltered' else None)
        else:
            analysis=analyze(folder,input_hz,output_hz);print('PASS DECIMATOR',name,analysis,flush=True);run=dict(name=name,result='pass',clock_hz=clock,input_hz=input_hz,output_hz=output_hz,analysis=analysis)
        run.update(input_trace_sha256=sha(folder/'inputs.csv'),output_trace_sha256=sha(folder/'outputs.csv'),log_sha256=sha(folder/'simulation.log'));runs.append(run)
        (out/'checkpoint.json').write_text(json.dumps(dict(source_hashes=before,frequency=frequency,runs=runs),indent=2)+'\n',encoding='utf-8')
    require(before=={p.relative_to(ROOT).as_posix():sha(p) for p in tracked},'sources unchanged')
    (out/'result.json').write_text(json.dumps(dict(result='pass',source_hashes=before,frequency=frequency,runs=runs,
        integrated_in_card=False,native_source_rate_conversion=False,board_test=False,firmware_used=False),indent=2)+'\n',encoding='utf-8')
if __name__=='__main__':main()
