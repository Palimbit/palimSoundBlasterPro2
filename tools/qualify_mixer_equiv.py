#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Qualify the sparse equivalent stereo mixer, without source-core integration."""
import argparse,csv,json,os,subprocess
from pathlib import Path
from qualify_card import ROOT,sha,require
from build_cleanup import remove_compiler_cache
from mixer_model import Model,VOLT_BITS,emit_coefficients
from mixer_reference import verify_reference

FIELDS=('opl_node','cms_l_source','cms_l_node','cms_r_source','cms_r_node','left','right')

def analyze(path,clock,rate):
    integer=Model(rate,True);floating=Model(rate);previous=None;counts={};errors=[0.0]*7;last={};clips=0
    with path.open(newline='') as stream:
        for entry in csv.DictReader(stream):
            r={k:int(v) for k,v in entry.items()};seg=r['segment']
            if seg!=previous and seg in (0,10):integer=Model(rate,True);floating=Model(rate)
            previous=seg;inputs=[r[k] for k in ('dsp','opl','cms_l','cms_r')];actual=[r[k] for k in FIELDS]
            expected,clip=integer.tick(inputs);ideal,_=floating.tick([v/(1<<VOLT_BITS) for v in inputs])
            require(actual==expected and r['clipped']==int(clip),'mixer state reference mismatch')
            if seg<8:
                for i in range(7):errors[i]=max(errors[i],abs(actual[i]/(1<<VOLT_BITS)-ideal[i]))
            require(r['interval'] in (clock//rate,clock//rate+1),'sample interval')
            last[seg]=r;counts[seg]=counts.get(seg,0)+1;clips+=r['clipped']
    require(counts=={0:128,1:4096,2:4096,3:4096,4:4096,5:4096,6:8192,7:4096,8:4096,9:4096,10:128},'complete mixer stimulus')
    require(max(errors)<.00001,'floating equivalent mixer within 10uV in nominal segments')
    gains=[last[seg]['left' if seg!=4 else 'right']/(1<<VOLT_BITS) for seg in (1,2,3,4)]
    for actual,expected in zip(gains,(-10000/27000,-10000/(15000+2*2200),-10000/58500,-10000/58500)):
        require(abs(actual-expected)<.00001,'physical DC gain and OPL dual loading')
    return dict(samples=sum(counts.values()),counts={str(k):v for k,v in counts.items()},max_float_error_volts=errors,dc_gains=gains,
        numerical_clipped_samples=clips,float_scope='nominal segments 0-7 only; saturation stress verified against integer model')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--clocks',type=int,nargs='+',default=[50000000,28125000]);p.add_argument('--rates',type=int,nargs='+',default=[192000,384000]);p.add_argument('--negative-controls',action='store_true');a=p.parse_args()
    out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'local output');out.mkdir(parents=True,exist_ok=False)
    reference=verify_reference();core=ROOT/'rtl/analog/sb_mixer_equiv.sv';header=ROOT/'rtl/analog/sb_mixer_equiv_coeffs.svh'
    require(header.read_text(encoding='utf-8')==emit_coefficients(),'generated sparse coefficients')
    sources=[core,ROOT/'tests/sb_mixer_equiv_tb.sv']
    tracked=sources+[header,Path(__file__)]+[ROOT/'tools'/n for n in ('mixer_model.py','mixer_reference.py','dac_switched_model.py','dac_linear_model.py','switched_reference.py','dac_topology.py','qualify_card.py','build_cleanup.py')]
    before={p.relative_to(ROOT).as_posix():sha(p) for p in tracked}
    (out/'input_manifest.json').write_text(json.dumps(dict(source_hashes=before,reference=reference),indent=2)+'\n',encoding='utf-8')
    env=os.environ.copy();env['PATH']='C:/msys64/ucrt64/bin;C:/msys64/usr/bin;'+env['PATH'];env['VERILATOR_ROOT']=(ROOT/'work/toolchain/ucrt64/share/verilator').as_posix()
    cases=[(f'{c}-{r}',c,r,None,None) for c in a.clocks for r in a.rates]
    if a.negative_controls:
        cases += [('negative-live-input',a.clocks[0],a.rates[0],('held[selected-7]',"(selected==7?dsp_volts:selected==8?opl_volts:selected==9?cms_left_equiv_volts:cms_right_equiv_volts)"),'captured input remains isolated'),
            ('negative-swap-cms',a.clocks[0],a.rates[0],('held[2]<=cms_left_equiv_volts;held[3]<=cms_right_equiv_volts;',
                'held[2]<=cms_right_equiv_volts;held[3]<=cms_left_equiv_volts;'),'CMS left remains left'),
            ('negative-opl-scale',a.clocks[0],a.rates[0],('operand*coefficient(slot)','operand*(selected==8 ? coefficient(slot) <<< 1 : coefficient(slot))'),'mixer state reference mismatch')]
    runs=[];negatives=[]
    for name,clock,rate,mutation,rejection in cases:
        folder=out/name;folder.mkdir();(folder/'tmp').mkdir();env.update(TEMP=str(folder/'tmp'),TMP=str(folder/'tmp'),TMPDIR=str(folder/'tmp'))
        selected=list(sources)
        if mutation:
            old,new=mutation;text=core.read_text(encoding='utf-8');require(text.count(old)==1,'mutation site');local=folder/core.name;local.write_text(text.replace(old,new),encoding='utf-8');selected[0]=local
        print('RUN MIXER',name,flush=True)
        commands=[([ROOT/'work/toolchain/ucrt64/bin/verilator_bin.exe','--cc','--exe','--main','--timing','--assert','-Wno-fatal','--top-module','sb_mixer_equiv_tb','--Mdir','obj_dir','-I'+str(header.parent),'-CFLAGS','-std=c++20 -D_GLIBCXX_USE_CXX11_ABI=0',f'-GCLOCK_HZ={clock}',f'-GSAMPLE_HZ={rate}']+selected,'compile.log'),
            (['C:/msys64/ucrt64/bin/mingw32-make.exe','-C','obj_dir','-f','Vsb_mixer_equiv_tb.mk','-j2'],'build.log'),
            ([folder/'obj_dir/Vsb_mixer_equiv_tb.exe'],'simulation.log')]
        for command,logname in commands:
            with (folder/logname).open('w') as log:code=subprocess.run([str(x) for x in command],cwd=folder,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
            if mutation and logname=='simulation.log' and name!='negative-opl-scale':
                require(code!=0 and rejection in (folder/logname).read_text(),'expected mixer negative rejection')
            else:require(code==0,(folder/logname).read_text()[-6000:])
            if logname=='build.log':remove_compiler_cache(folder)
        if name=='negative-opl-scale':
            try:analyze(folder/'trace.csv',clock,rate)
            except RuntimeError as error:
                require(str(error)==rejection,'specific numerical rejection');(folder/'analysis.log').write_text(rejection+'\n',encoding='utf-8')
            else:raise RuntimeError('negative must fail')
        if mutation:
            negatives.append(dict(name=name,result='rejected',assertion=rejection,mutant_sha256=sha(local),log_sha256=sha(folder/'simulation.log'),
                analysis_log_sha256=sha(folder/'analysis.log') if name=='negative-opl-scale' else None))
        else:
            analysis=analyze(folder/'trace.csv',clock,rate);runs.append(dict(name=name,clock_hz=clock,sample_hz=rate,trace_sha256=sha(folder/'trace.csv'),analysis=analysis));print('PASS MIXER',name,analysis,flush=True)
        (out/'checkpoint.json').write_text(json.dumps(dict(source_hashes=before,runs=runs,negative_controls=negatives),indent=2)+'\n',encoding='utf-8')
    require(before=={p.relative_to(ROOT).as_posix():sha(p) for p in tracked},'sources unchanged')
    (out/'result.json').write_text(json.dumps(dict(result='pass',source_hashes=before,reference=reference,runs=runs,negative_controls=negatives,
        integrated_in_card=False,absolute_digital_source_scales_calibrated=False,board_test=False,firmware_used=False),indent=2)+'\n',encoding='utf-8')
if __name__=='__main__':main()
