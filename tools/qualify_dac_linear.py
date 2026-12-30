#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise isolated linear DAC RTL against physical-voltage and integer models."""
import argparse,csv,json,math,os,re,subprocess
from pathlib import Path
from qualify_card import ROOT,sha,require
from build_cleanup import remove_compiler_cache
from dac_linear_model import Filter,coefficients,quantized,analog,discrete,sine_fit,DAC_SCALE,VOLT_BITS

def analyze(path,clock,rate):
    fixed=[Filter(c,True) for c in quantized(rate)];floating=[Filter(c) for c in coefficients(rate)]
    previous=-1;count=0;max_error=[0.0,0.0];tones={};dc={};segments={}
    with path.open(newline='') as stream:
        for raw in csv.DictReader(stream):
            row={k:int(v) for k,v in raw.items()};segment=row['segment'];index=row['index'];code=row['code']
            if segment!=previous:
                fixed=[Filter(c,True) for c in quantized(rate)];floating=[Filter(c) for c in coefficients(rate)];previous=segment
            x=fixed[0].tick(code*DAC_SCALE);y=fixed[1].tick(x)
            require((x,y)==(row['filtered'],row['mixed']),'fixed-point DAC path differs from reference')
            fx=floating[0].tick(code*(5/2700)*1500/256);fy=floating[1].tick(fx)
            for i,(actual,ideal) in enumerate([(x,fx),(y,fy)]):max_error[i]=max(max_error[i],abs(actual/(1<<VOLT_BITS)-ideal))
            require(row['interval'] in (clock//rate,clock//rate+1),'synchronous sample cadence')
            if row['frequency'] and index>=2048:tones.setdefault(row['frequency'],[[],[],[]]);tones[row['frequency']][0].append(code);tones[row['frequency']][1].append(x);tones[row['frequency']][2].append(y)
            if segment==3 and index%512>=480:dc.setdefault(code,[[],[]]);dc[code][0].append(x/(1<<VOLT_BITS));dc[code][1].append(y/(1<<VOLT_BITS))
            segments[segment]=segments.get(segment,0)+1;count+=1
    require(segments=={0:1024,1:4096,2:4096,3:131072,**{n:8192 for n in range(4,11)},11:4096,12:1024},'complete stimulus set')
    require(max(max_error)<.001,'floating physical model within 1mV')
    lp0,mix0=analog(0);dc_error=0
    require(set(dc)==set(range(256)),'all DAC codes')
    for code,values in dc.items():
        iv=code*(5/2700)*1500/256
        dc_error=max(dc_error,abs(sum(values[0])/len(values[0])-iv*lp0.real),abs(sum(values[1])/len(values[1])-iv*(lp0*mix0).real))
    require(dc_error<.001,'all codes match nominal DC within 1mV')
    response=[]
    for hz,values in sorted(tones.items()):
        input_amplitude=sine_fit(values[0],hz,rate)*(5/2700)*1500/256
        observed=[sine_fit(v,hz,rate)/(1<<VOLT_BITS)/input_amplitude for v in values[1:]]
        lpm,mixm=coefficients(rate);expected=[abs(discrete(lpm,hz,rate)),abs(discrete(lpm,hz,rate)*discrete(mixm,hz,rate))]
        lpa,mixa=analog(hz);continuous=[abs(lpa),abs(lpa*mixa)]
        error=[20*math.log10(o/e) for o,e in zip(observed,expected)]
        require(max(abs(e) for e in error)<.02,'measured sine gain within .02dB of discrete transfer')
        response.append(dict(frequency_hz=hz,observed=observed,bilinear=expected,analog=continuous,error_db=error,
            discretization_error_db=[20*math.log10(e/a) for e,a in zip(expected,continuous)]))
    return dict(samples=count,segments=segments,max_float_error_volts=max_error,max_dc_error_volts=dc_error,tones=response)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--clocks',type=int,nargs='+',default=[50000000,28125000]);p.add_argument('--rates',type=int,nargs='+',default=[192000,384000]);p.add_argument('--negative-controls',action='store_true');a=p.parse_args()
    out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'local output');out.mkdir(parents=True,exist_ok=False)
    source=ROOT/'rtl/analog/sb_dac_linear.sv';sources=[ROOT/'rtl/analog/sb_linear_biquad.sv',source,ROOT/'tests/sb_dac_linear_tb.sv']
    tracked=sources+[Path(__file__),ROOT/'tools/dac_linear_model.py',ROOT/'tools/build_cleanup.py'];before={p.relative_to(ROOT).as_posix():sha(p) for p in tracked}
    text=source.read_text(encoding='utf-8');names=['L0','L1','LA1','LA2','M0','MA1'];selectors=[(0,0),(0,1),(0,3),(0,4),(1,0),(1,3)]
    for name,(stage,index) in zip(names,selectors):
        found=re.search(r'localparam integer '+name+r'=SAMPLE_HZ==192000\?(-?\d+):(-?\d+);',text)
        require(found is not None and [int(found[1]),int(found[2])]==[quantized(r)[stage][index] for r in (192000,384000)],'derived RTL coefficient '+name)
    require(DAC_SCALE==11378 and "32'd11378" in text,'DAC voltage coefficient')
    env=os.environ.copy();env['PATH']='C:/msys64/ucrt64/bin;C:/msys64/usr/bin;'+env['PATH'];env['VERILATOR_ROOT']=(ROOT/'work/toolchain/ucrt64/share/verilator').as_posix()
    cases=[(f'{c}-{r}',c,r,None) for c in a.clocks for r in a.rates]
    if a.negative_controls:
        cases += [('negative-bypass',a.clocks[0],a.rates[0],('.B0(L0),.B1(L1),.B2(L0),.A1(LA1),.A2(LA2)',".B0(268435456),.B1(0),.B2(0),.A1(0),.A2(0)")),
            ('negative-polarity',a.clocks[0],a.rates[0],('.B0(M0),.B1(M0),.A1(MA1)','.B0(-M0),.B1(-M0),.A1(MA1)'))]
    runs=[];negative=[]
    for label,clock,rate,mutation in cases:
        folder=out/label;folder.mkdir();(folder/'tmp').mkdir();env.update(TEMP=str(folder/'tmp'),TMP=str(folder/'tmp'),TMPDIR=str(folder/'tmp'))
        selected=list(sources)
        if mutation:
            old,new=mutation;require(text.count(old)==1,'mutation site');local=folder/source.name;local.write_text(text.replace(old,new),encoding='utf-8');selected[selected.index(source)]=local
        print('RUN DAC LINEAR',label,flush=True)
        commands=[([ROOT/'work/toolchain/ucrt64/bin/verilator_bin.exe','--cc','--exe','--main','--timing','--assert','-Wno-fatal','--top-module','sb_dac_linear_tb','--Mdir','obj_dir','-CFLAGS','-std=c++20 -D_GLIBCXX_USE_CXX11_ABI=0',f'-GCLOCK_HZ={clock}',f'-GSAMPLE_HZ={rate}']+selected,'compile.log'),
            (['C:/msys64/ucrt64/bin/mingw32-make.exe','-C','obj_dir','-f','Vsb_dac_linear_tb.mk','-j2'],'build.log'),([folder/'obj_dir/Vsb_dac_linear_tb.exe'],'simulation.log')]
        for command,logname in commands:
            with (folder/logname).open('w') as log:code=subprocess.run([str(x) for x in command],cwd=folder,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
            require(code==0,(folder/logname).read_text()[-6000:])
            if logname=='build.log':remove_compiler_cache(folder)
        if mutation:
            try:analyze(folder/'trace.csv',clock,rate)
            except RuntimeError as error:require('fixed-point DAC path' in str(error),'expected negative rejection');negative.append(dict(name=label,result='rejected',reason=str(error),mutant_sha256=sha(local),trace_sha256=sha(folder/'trace.csv')))
            else:raise RuntimeError('negative passed')
        else:
            analysis=analyze(folder/'trace.csv',clock,rate);runs.append(dict(name=label,clock_hz=clock,sample_hz=rate,trace_sha256=sha(folder/'trace.csv'),analysis=analysis))
            print('PASS DAC',label,'max errors V',analysis['max_float_error_volts'],flush=True)
    require(before=={p.relative_to(ROOT).as_posix():sha(p) for p in tracked},'source stability')
    (out/'result.json').write_text(json.dumps(dict(result='pass',source_hashes=before,runs=runs,negative_controls=negative,
        integrated_in_card=False,board_test=False,firmware_used=False),indent=2)+'\n',encoding='utf-8')
if __name__=='__main__':main()
