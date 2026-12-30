#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Qualify switched capacitor state, coupling and a shared synchronous MAC."""
import argparse,csv,json,math,os,subprocess
from pathlib import Path
from qualify_card import ROOT,sha,require
from build_cleanup import remove_compiler_cache
from dac_switched_model import Model,VOLT_BITS,emit_coefficients
from switched_reference import verify_reference

def analyze(path,clock,rate):
    integer=Model(rate,True);floating=Model(rate);previous=None;counts={};errors=[0.0]*5;first={};last={};tail=None
    with path.open(newline='') as stream:
        for entry in csv.DictReader(stream):
            r={k:int(v) for k,v in entry.items()};seg=r['segment']
            if seg!=previous and seg in (0,8,10):integer=Model(rate,True);floating=Model(rate)
            previous=seg;actual=[r[k] for k in ('z','filtered','mixed','coupling_cap','coupled')]
            expected=integer.tick(r['code'],r['mute']);ideal=floating.tick(r['code'],r['mute'])
            require(actual==expected,'switched state reference mismatch')
            for i in range(5):errors[i]=max(errors[i],abs(actual[i]/(1<<VOLT_BITS)-ideal[i]))
            require(r['interval'] in (clock//rate,clock//rate+1),'sample interval')
            first.setdefault(seg,r);last[seg]=r;counts[seg]=counts.get(seg,0)+1
            if seg==9 and r['index']==rate//10:tail=r['coupled']
    require(counts=={0:256,1:rate//20,2:rate//20,3:rate//20,4:4096,5:4096,6:4096,7:4096,9:rate//2,8:256,10:256},'complete switched stimulus')
    require(max(errors)<.002,'floating switched model within 2mV')
    require(first[2]['code']==255 and first[2]['filtered']>0,'mute retains C35 at switching')
    require(abs(last[2]['filtered'])<100 and abs(last[2]['coupling_cap'])>10000,'mute decay with coupling charge retained')
    require(last[3]['filtered']>1<<VOLT_BITS,'unmute restores path')
    require(tail and .12<abs(last[9]['coupled']/tail)<.15,'coupling tail follows expected ~0.2s time constant')
    return dict(samples=sum(counts.values()),counts={str(k):v for k,v in counts.items()},max_float_error_volts=errors,
        first_mute={k:first[2][k] for k in ('filtered','mixed','coupling_cap','coupled')},
        tail_ratio=abs(last[9]['coupled']/tail),tail_expected_ratio=math.exp(-.4/.2))

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--clocks',type=int,nargs='+',default=[50000000,28125000]);p.add_argument('--rates',type=int,nargs='+',default=[192000,384000]);p.add_argument('--negative-controls',action='store_true');a=p.parse_args()
    out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'local output');out.mkdir(parents=True,exist_ok=False)
    reference=verify_reference();core=ROOT/'rtl/analog/sb_dac_switched.sv';header=ROOT/'rtl/analog/sb_dac_switched_coeffs.svh'
    require(header.read_text(encoding='utf-8')==emit_coefficients(),'derived coefficient table')
    sources=[core,ROOT/'tests/sb_dac_switched_tb.sv'];tracked=sources+[header,Path(__file__),ROOT/'tools/dac_switched_model.py',ROOT/'tools/switched_reference.py',ROOT/'tools/dac_topology.py',ROOT/'tools/dac_linear_model.py',ROOT/'tools/build_cleanup.py']
    before={p.relative_to(ROOT).as_posix():sha(p) for p in tracked}
    (out/'input_manifest.json').write_text(json.dumps(dict(source_hashes=before,reference=reference),indent=2)+'\n',encoding='utf-8')
    env=os.environ.copy();env['PATH']='C:/msys64/ucrt64/bin;C:/msys64/usr/bin;'+env['PATH'];env['VERILATOR_ROOT']=(ROOT/'work/toolchain/ucrt64/share/verilator').as_posix()
    cases=[(f'{c}-{r}',c,r,None) for c in a.clocks for r in a.rates]
    if a.negative_controls:
        cases += [('negative-zero-code',a.clocks[0],a.rates[0],("input_volts<=$signed(scaled[31:0]);held_mute<=mute;","input_volts<=mute?32'sd0:$signed(scaled[31:0]);held_mute<=0;")),
            ('negative-clear-state',a.clocks[0],a.rates[0],('busy<=1;slot<=0;row<=0;column<=0;accumulator<=0;',
                'if(mute)for(integer i=0;i<5;i++)state[i]<=0;\n                busy<=1;slot<=0;row<=0;column<=0;accumulator<=0;'))]
    runs=[];negatives=[]
    for name,clock,rate,mutation in cases:
        folder=out/name;folder.mkdir();(folder/'tmp').mkdir();env.update(TEMP=str(folder/'tmp'),TMP=str(folder/'tmp'),TMPDIR=str(folder/'tmp'))
        selected=list(sources)
        if mutation:
            old,new=mutation;text=core.read_text(encoding='utf-8');require(text.count(old)==1,'mutation site');local=folder/core.name;local.write_text(text.replace(old,new),encoding='utf-8');selected[0]=local
        print('RUN SWITCHED',name,flush=True)
        commands=[([ROOT/'work/toolchain/ucrt64/bin/verilator_bin.exe','--cc','--exe','--main','--timing','--assert','-Wno-fatal','--top-module','sb_dac_switched_tb','--Mdir','obj_dir','-I'+str(header.parent),'-CFLAGS','-std=c++20 -D_GLIBCXX_USE_CXX11_ABI=0',f'-GCLOCK_HZ={clock}',f'-GSAMPLE_HZ={rate}']+selected,'compile.log'),
            (['C:/msys64/ucrt64/bin/mingw32-make.exe','-C','obj_dir','-f','Vsb_dac_switched_tb.mk','-j2'],'build.log'),
            ([folder/'obj_dir/Vsb_dac_switched_tb.exe']+(['+SHORT'] if mutation else []),'simulation.log')]
        for command,logname in commands:
            with (folder/logname).open('w') as log:code=subprocess.run([str(x) for x in command],cwd=folder,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
            if mutation and logname=='simulation.log':
                assertion='ideal clamp establishes C51=-C35' if name=='negative-zero-code' else 'state holds until valid commit'
                require(code!=0 and assertion in (folder/logname).read_text(),'expected switched negative rejection')
            else:require(code==0,(folder/logname).read_text()[-6000:])
            if logname=='build.log':remove_compiler_cache(folder)
        if mutation:
            negatives.append(dict(name=name,result='rejected',assertion=assertion,mutant_sha256=sha(local),log_sha256=sha(folder/'simulation.log')))
        else:
            analysis=analyze(folder/'trace.csv',clock,rate);runs.append(dict(name=name,clock_hz=clock,sample_hz=rate,trace_sha256=sha(folder/'trace.csv'),analysis=analysis));print('PASS SWITCHED',name,analysis,flush=True)
        (out/'checkpoint.json').write_text(json.dumps(dict(source_hashes=before,runs=runs,negative_controls=negatives),indent=2)+'\n',encoding='utf-8')
    require(before=={p.relative_to(ROOT).as_posix():sha(p) for p in tracked},'sources unchanged')
    (out/'result.json').write_text(json.dumps(dict(result='pass',source_hashes=before,reference=reference,runs=runs,negative_controls=negatives,
        integrated_in_card=False,board_test=False,firmware_used=False),indent=2)+'\n',encoding='utf-8')
if __name__=='__main__':main()
