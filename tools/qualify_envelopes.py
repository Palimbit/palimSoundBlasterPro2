#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare steady SAA1099 envelopes to Philips 1984 figures, not core tables."""
import argparse,csv,hashlib,json,os,subprocess
from pathlib import Path
from qualify_card import ROOT,sha,require
from build_cleanup import remove_compiler_cache

def level(shape,step,resolution):
    # Compare after >=64 clocks: initialization/control buffering has drained.
    n=step*(2 if resolution else 1)
    if shape==0:v=0
    elif shape==1:v=15
    elif shape in (2,4,6):v=0  # One-shot completed; Fig.5 c/e/g end at zero.
    elif shape==3:v=15-(n%16)
    elif shape==5:
        k=n%32;v=k if k<16 else 31-k
    else:v=n%16
    return v & (14 if resolution else 15)

def analyze(path):
    cases={};mismatches=[];checked=0
    with path.open(newline='') as stream:
        for raw in csv.DictReader(stream):
            row={k:int(v) for k,v in raw.items()};case=row['case'];cases.setdefault(case,[]).append(row)
            if row['step']<65:continue
            require((row['pcm_left']==0)==(row['left']==0) and (row['pcm_right']==0)==(row['right']==0),'envelope levels reach public output')
            require(row['other_left']==0 and row['other_right']==0,'other chip remains silent')
            if row['left']==row['right']:require(row['pcm_left']==row['pcm_right'],'equal envelope produces equal stereo output')
            left=level(row['shape'],row['step'],row['resolution']);maximum=14 if row['resolution'] else 15
            right=maximum-left if row['invert'] else left;checked+=1
            if (row['left'],row['right'])!=(left,right):
                mismatches.append(dict(case=case,chip=row['chip'],group=row['group'],external=row['external'],
                    shape=row['shape'],resolution=row['resolution'],invert=row['invert'],step=row['step'],
                    expected=[left,right],actual=[row['left'],row['right']]))
    require(len(cases)==256 and all(len(rows)==128 for rows in cases.values()),'complete envelope matrix')
    return dict(cases=256,checked_steps=checked,mismatch_steps=len(mismatches),
        mismatch_shapes=sorted({m['shape'] for m in mismatches}),first_mismatches=mismatches[:24])

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--clocks',type=int,nargs='+',default=[50000000,28125000]);p.add_argument('--source',type=Path)
    p.add_argument('--expect-mismatch',action='store_true');a=p.parse_args()
    out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'output under build');out.mkdir(parents=True,exist_ok=False)
    manifest=json.loads((ROOT/'docs/cms-dependency.json').read_text())
    for name,digest in manifest['files'].items():require(sha(ROOT/'reference/saa1099'/name)==digest,'original CMS unchanged')
    source=a.source or ROOT/'reference/saa1099/saa1099.sv'
    sources=[source,ROOT/'rtl/card/sb_cms_pair.sv',ROOT/'tests/sb_envelope_tb.sv']
    tracked=sources+[Path(__file__),ROOT/'tools/build_cleanup.py'];before={str(p.resolve()):sha(p) for p in tracked}
    env=os.environ.copy();env['PATH']='C:/msys64/ucrt64/bin;C:/msys64/usr/bin;'+env['PATH']
    env['VERILATOR_ROOT']=(ROOT/'work/toolchain/ucrt64/share/verilator').as_posix();runs=[]
    for clock in a.clocks:
        folder=out/str(clock);folder.mkdir();(folder/'tmp').mkdir();env.update(TEMP=str(folder/'tmp'),TMP=str(folder/'tmp'),TMPDIR=str(folder/'tmp'))
        commands=[([ROOT/'work/toolchain/ucrt64/bin/verilator_bin.exe','--cc','--exe','--main','--timing','--assert','-Wno-fatal',
            '--top-module','sb_envelope_tb','--Mdir','obj_dir','-CFLAGS','-std=c++20 -D_GLIBCXX_USE_CXX11_ABI=0',f'-GCLOCK_HZ={clock}']+sources,'compile.log'),
            (['C:/msys64/ucrt64/bin/mingw32-make.exe','-C','obj_dir','-f','Vsb_envelope_tb.mk','-j2'],'build.log'),
            ([folder/'obj_dir/Vsb_envelope_tb.exe'],'simulation.log')]
        print('RUN ENVELOPES',clock,flush=True)
        for command,logname in commands:
            with (folder/logname).open('w') as log:code=subprocess.run([str(x.resolve()) if isinstance(x,Path) else x for x in command],cwd=folder,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
            require(code==0,(folder/logname).read_text()[-7000:])
            if logname=='build.log':remove_compiler_cache(folder)
        analysis=analyze(folder/'trace.csv');runs.append(dict(clock_hz=clock,trace_sha256=sha(folder/'trace.csv'),analysis=analysis))
        print(json.dumps(analysis),flush=True)
        require((analysis['mismatch_steps']>0)==a.expect_mismatch,'expected comparison outcome')
    require(before=={str(p.resolve()):sha(p) for p in tracked},'sources stable')
    (out/'result.json').write_text(json.dumps(dict(result='mismatch documented' if a.expect_mismatch else 'pass',sources=before,runs=runs,
        oracle='Philips/Mullard August1984 pp4,5,13-15; steady >=65 clocks; shape formulas authored independently',
        firmware_used=False,board_test=False),indent=2)+'\n')
if __name__=='__main__':main()
