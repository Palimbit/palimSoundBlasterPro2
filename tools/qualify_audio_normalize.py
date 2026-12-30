#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""PCM16 output units, rail protection, signed rounding and streaming contract."""
import argparse,csv,json,os,subprocess
from pathlib import Path
from qualify_card import ROOT,sha,require
from build_cleanup import remove_compiler_cache

def convert(value,scale):
    # Independent integer quotient/remainder with an explicit half-way test.
    numerator=abs(value)*32768;denominator=(1<<28)*(1<<scale)
    quotient,remainder=divmod(numerator,denominator)
    if 2*remainder>=denominator:quotient+=1
    result=-quotient if value<0 else quotient
    return max(-32768,min(32767,result)),int(not -32768<=result<=32767)

def analyze(path):
    counts={};scales={};max_error=0.0;clips=[0,0];centers={s:set() for s in range(4)};total=0
    with path.open(newline='') as stream:
        for raw in csv.DictReader(stream):
            r={k:int(v) for k,v in raw.items()};s=r['scale'];seg=r['segment'];counts[seg]=counts.get(seg,0)+1;scales[s]=scales.get(s,0)+1
            for side in ('l','r'):
                expected,clip=convert(r['in_'+side],s)
                require((r['out_'+side],r['clip_'+side])==(expected,clip),'normalizer reference mismatch')
                if not clip:
                    represented=expected*(1<<s)/32768;volts=r['in_'+side]/(1<<28)
                    max_error=max(max_error,abs(represented-volts)/((1<<s)/32768))
                clips[side=='r']+=clip
            if seg==1:centers[s].add(r['out_l'])
            total+=1
    require(all(c==set(range(-32768,32768)) for c in centers.values()),'all PCM16 centers at each scale')
    boundary_count=4*3*sum((q>=-8 and q<=8) or q<=-32760 or q>=32760 or q%257==0 for q in range(-32769,32769))
    require(counts=={1:4*65536,2:boundary_count,3:8192,4:9,5:1},'complete center/boundary/random stimulus')
    require(max_error<=.5,'maximum half output LSB rounding error')
    return dict(frames=total,counts={str(k):v for k,v in counts.items()},scale_counts=scales,max_unclipped_error_lsb=max_error,clipped_frames_per_channel=clips,pcm_centers_per_scale=65536)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--negative-controls',action='store_true');a=p.parse_args()
    out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'local output');out.mkdir(parents=True,exist_ok=False)
    core=ROOT/'rtl/analog/sb_audio_normalize.sv';sources=[core,ROOT/'tests/sb_audio_normalize_tb.sv'];tracked=sources+[Path(__file__),ROOT/'tools/build_cleanup.py',ROOT/'tools/qualify_card.py']
    before={p.relative_to(ROOT).as_posix():sha(p) for p in tracked}
    (out/'inputs.json').write_text(json.dumps(dict(source_hashes=before),indent=2)+'\n',encoding='utf-8')
    env=os.environ.copy();env['PATH']='C:/msys64/ucrt64/bin;C:/msys64/usr/bin;'+env['PATH'];env['VERILATOR_ROOT']=(ROOT/'work/toolchain/ucrt64/share/verilator').as_posix()
    cases=[(str(c),c,None) for c in (50000000,28125000)]
    if a.negative_controls:
        cases += [('negative-truncation',50000000,("(magnitude+(34'sd1 << (SHIFT-1)))","magnitude")),
            ('negative-wrap',50000000,("convert={1'b1,16'h7fff};","convert={1'b1,value[15:0]};"))]
    runs=[]
    for name,clock,mutation in cases:
        folder=out/name;folder.mkdir();(folder/'tmp').mkdir();env.update(TEMP=str(folder/'tmp'),TMP=str(folder/'tmp'),TMPDIR=str(folder/'tmp'));selected=list(sources)
        if mutation:
            old,new=mutation;text=core.read_text(encoding='utf-8');require(text.count(old)==1,'mutation site');local=folder/core.name;local.write_text(text.replace(old,new),encoding='utf-8');selected[0]=local
        print('RUN NORMALIZE',name,flush=True)
        commands=[([ROOT/'work/toolchain/ucrt64/bin/verilator_bin.exe','--cc','--exe','--main','--timing','--assert','-Wno-fatal','--top-module','sb_audio_normalize_tb','--Mdir','obj_dir','-CFLAGS','-std=c++20 -D_GLIBCXX_USE_CXX11_ABI=0',f'-GCLOCK_HZ={clock}']+selected,'compile.log'),
            (['C:/msys64/ucrt64/bin/mingw32-make.exe','-C','obj_dir','-f','Vsb_audio_normalize_tb.mk','-j2'],'build.log'),([folder/'obj_dir/Vsb_audio_normalize_tb.exe'],'simulation.log')]
        for command,logname in commands:
            with (folder/logname).open('w') as log:code=subprocess.run([str(x) for x in command],cwd=folder,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
            require(code==0,(folder/logname).read_text()[-5000:])
            if logname=='build.log':remove_compiler_cache(folder)
        if mutation:
            try:analyze(folder/'trace.csv')
            except RuntimeError as exc:
                require(str(exc)=='normalizer reference mismatch','specific negative rejection');(folder/'analysis.log').write_text(str(exc)+'\n',encoding='utf-8')
            else:raise RuntimeError('negative control must fail')
            run=dict(name=name,result='rejected',mutant_sha256=sha(local),analysis_log_sha256=sha(folder/'analysis.log'))
        else:
            analysis=analyze(folder/'trace.csv');print('PASS NORMALIZE',name,analysis,flush=True);run=dict(name=name,result='pass',clock_hz=clock,analysis=analysis)
        run.update(trace_sha256=sha(folder/'trace.csv'),log_sha256=sha(folder/'simulation.log'));runs.append(run)
        (out/'checkpoint.json').write_text(json.dumps(dict(source_hashes=before,runs=runs),indent=2)+'\n',encoding='utf-8')
    require(before=={p.relative_to(ROOT).as_posix():sha(p) for p in tracked},'sources unchanged')
    (out/'result.json').write_text(json.dumps(dict(result='pass',source_hashes=before,runs=runs,full_scale_volts=[1,2,4,8],default_reference_volts=4,
        calibration_status='engineering output reference, no source amplitude calibration implied',integrated_in_card=False,board_test=False,firmware_used=False),indent=2)+'\n',encoding='utf-8')
if __name__=='__main__':main()
