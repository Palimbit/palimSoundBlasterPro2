#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Qualify loaded volume and input capacitor, transaction isolation and controls."""
import argparse,csv,json,os,subprocess
from pathlib import Path
from qualify_card import ROOT,sha,require
from build_cleanup import remove_compiler_cache
from dac_volume_model import Model,VOLT_BITS,emit_coefficients
from volume_reference import verify_reference

FIELDS=('z','filtered','mixed','coupling_cap','coupled','input_cap','input')

def analyze(path,clock,rate):
    integer=Model(rate,True);floating=Model(rate);previous=None;counts={};errors=[0.0]*7;first={};last={}
    with path.open(newline='') as stream:
        for entry in csv.DictReader(stream):
            r={k:int(v) for k,v in entry.items()};seg=r['segment']
            if seg!=previous and seg in (0,9,10):integer=Model(rate,True);floating=Model(rate)
            previous=seg;actual=[r[k] for k in FIELDS]
            expected=integer.tick(r['code'],r['mute'],r['setting']);ideal=floating.tick(r['code'],r['mute'],r['setting'])
            require(actual==expected,'volume state reference mismatch')
            for i in range(7):errors[i]=max(errors[i],abs(actual[i]/(1<<VOLT_BITS)-ideal[i]))
            require(r['interval'] in (clock//rate,clock//rate+1),'sample interval')
            first.setdefault(seg,r);last[seg]=r;counts[seg]=counts.get(seg,0)+1
    require(counts=={0:128,1:rate//25,2:rate//25,3:rate//25,4:4096,5:4096,6:4096,7:rate//10,8:3*rate//10,9:128,10:128},'complete volume stimulus')
    require(max(errors)<.002,'floating volume model within 2mV')
    require(first[2]['filtered']>0 and first[2]['input_cap']!=0,'mute retains stored capacitor state')
    require(abs(first[7]['input_cap'])>1000,'minimum setting retains C1 charge')
    require(abs(first[7]['input']+first[7]['input_cap'])<100,'grounded wiper leaves capacitor discharge signal')
    ratio=abs(last[7]['input_cap']/first[7]['input_cap']);require(.715<ratio<.718,'minimum setting C1 discharge tau=0.3s')
    return dict(samples=sum(counts.values()),counts={str(k):v for k,v in counts.items()},max_float_error_volts=errors,
        minimum_first_volts={k:first[7][k]/(1<<VOLT_BITS) for k in ('input_cap','input')},minimum_decay_ratio=ratio,
        minimum_expected_ratio=__import__('math').exp(-(rate//10-1)/rate/.3))

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--clocks',type=int,nargs='+',default=[50000000,28125000]);p.add_argument('--rates',type=int,nargs='+',default=[192000,384000]);p.add_argument('--negative-controls',action='store_true');a=p.parse_args()
    out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'local output');out.mkdir(parents=True,exist_ok=False)
    reference=verify_reference();core=ROOT/'rtl/analog/sb_dac_volume.sv';header=ROOT/'rtl/analog/sb_dac_volume_coeffs.svh'
    require(header.read_text(encoding='utf-8')==emit_coefficients(),'derived coefficient table')
    sources=[core,ROOT/'tests/sb_dac_volume_tb.sv']
    tracked=sources+[header,Path(__file__)]+[ROOT/'tools'/n for n in ('dac_volume_model.py','volume_reference.py','dac_switched_model.py','switched_reference.py','dac_topology.py','dac_linear_model.py','build_cleanup.py','qualify_card.py')]
    before={p.relative_to(ROOT).as_posix():sha(p) for p in tracked}
    (out/'input_manifest.json').write_text(json.dumps(dict(source_hashes=before,reference=reference),indent=2)+'\n',encoding='utf-8')
    env=os.environ.copy();env['PATH']='C:/msys64/ucrt64/bin;C:/msys64/usr/bin;'+env['PATH'];env['VERILATOR_ROOT']=(ROOT/'work/toolchain/ucrt64/share/verilator').as_posix()
    cases=[(f'{c}-{r}',c,r,None,None) for c in a.clocks for r in a.rates]
    if a.negative_controls:
        cases += [('negative-live-volume',a.clocks[0],a.rates[0],('coefficient(held_mute,held_volume,slot)','coefficient(held_mute,volume_setting,slot)'), 'captured metadata remains isolated'),
            ('negative-clear-c1',a.clocks[0],a.rates[0],('busy<=1;slot<=0;row<=0;column<=0;accumulator<=0;clipped<=0;',
                'if(volume_setting!=held_volume)state[5]<=0;\n                busy<=1;slot<=0;row<=0;column<=0;accumulator<=0;clipped<=0;'),'state holds until valid commit'),
            ('negative-ignore-volume',a.clocks[0],a.rates[0],('coefficient(held_mute,held_volume,slot)',"coefficient(held_mute,2'd3,slot)"),'volume state reference mismatch')]
    runs=[];negatives=[]
    for name,clock,rate,mutation,rejection in cases:
        folder=out/name;folder.mkdir();(folder/'tmp').mkdir();env.update(TEMP=str(folder/'tmp'),TMP=str(folder/'tmp'),TMPDIR=str(folder/'tmp'))
        selected=list(sources)
        if mutation:
            old,new=mutation;text=core.read_text(encoding='utf-8');require(text.count(old)==1,'mutation site');local=folder/core.name;local.write_text(text.replace(old,new),encoding='utf-8');selected[0]=local
        print('RUN VOLUME',name,flush=True)
        commands=[([ROOT/'work/toolchain/ucrt64/bin/verilator_bin.exe','--cc','--exe','--main','--timing','--assert','-Wno-fatal','--top-module','sb_dac_volume_tb','--Mdir','obj_dir','-I'+str(header.parent),'-CFLAGS','-std=c++20 -D_GLIBCXX_USE_CXX11_ABI=0',f'-GCLOCK_HZ={clock}',f'-GSAMPLE_HZ={rate}']+selected,'compile.log'),
            (['C:/msys64/ucrt64/bin/mingw32-make.exe','-C','obj_dir','-f','Vsb_dac_volume_tb.mk','-j2'],'build.log'),
            ([folder/'obj_dir/Vsb_dac_volume_tb.exe'],'simulation.log')]
        for command,logname in commands:
            with (folder/logname).open('w') as log:code=subprocess.run([str(x) for x in command],cwd=folder,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
            if mutation and logname=='simulation.log' and name!='negative-ignore-volume':
                require(code!=0 and rejection in (folder/logname).read_text(),'expected volume negative rejection')
            else:require(code==0,(folder/logname).read_text()[-6000:])
            if logname=='build.log':remove_compiler_cache(folder)
        if name=='negative-ignore-volume':
            try:analyze(folder/'trace.csv',clock,rate)
            except RuntimeError as error:
                require(str(error)==rejection,'specific numerical negative');(folder/'analysis.log').write_text(rejection+'\n',encoding='utf-8')
            else:raise AssertionError('negative must fail')
        if mutation:
            negatives.append(dict(name=name,result='rejected',assertion=rejection,mutant_sha256=sha(local),log_sha256=sha(folder/'simulation.log'),
                analysis_log_sha256=sha(folder/'analysis.log') if name=='negative-ignore-volume' else None))
        else:
            analysis=analyze(folder/'trace.csv',clock,rate);runs.append(dict(name=name,clock_hz=clock,sample_hz=rate,trace_sha256=sha(folder/'trace.csv'),analysis=analysis));print('PASS VOLUME',name,analysis,flush=True)
        (out/'checkpoint.json').write_text(json.dumps(dict(source_hashes=before,runs=runs,negative_controls=negatives),indent=2)+'\n',encoding='utf-8')
    require(before=={p.relative_to(ROOT).as_posix():sha(p) for p in tracked},'sources unchanged')
    (out/'result.json').write_text(json.dumps(dict(result='pass',source_hashes=before,reference=reference,runs=runs,negative_controls=negatives,
        integrated_in_card=False,board_test=False,firmware_used=False),indent=2)+'\n',encoding='utf-8')
if __name__=='__main__':main()
