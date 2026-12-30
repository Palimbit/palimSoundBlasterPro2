#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Four-state arithmetic, skew, throughput, tag-wrap and fault tests of the join."""
import argparse,csv,json,os,subprocess
from pathlib import Path
from qualify_card import ROOT,sha,require

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'local output');out.mkdir(parents=True,exist_ok=False)
    core=ROOT/'rtl/analog/sb_audio_frame_sum.sv';bench=ROOT/'tests/sb_audio_frame_sum_tb.sv'
    tracked=[core,bench,Path(__file__),ROOT/'tools/qualify_card.py'];before={f.relative_to(ROOT).as_posix():sha(f) for f in tracked}
    (out/'inputs.json').write_text(json.dumps(dict(source_hashes=before),indent=2)+'\n',encoding='utf-8')
    runtime=ROOT/'work/icarus/ucrt64/bin';compiler=runtime/'iverilog.exe';simulator=runtime/'vvp.exe'
    package=json.loads((ROOT/'work/icarus/package.json').read_text(encoding='utf-8'))
    require(package['sha256']=='fd4d7d7cb60cda1eb437f5476673503d92964cf47ce6c11b460eb3bd05c43582','identified Icarus package')
    binaries={f.name:sha(f) for f in (compiler,simulator)}
    env=os.environ.copy();env['PATH']=str(runtime)+';C:/msys64/ucrt64/bin;C:/msys64/usr/bin;'+env['PATH']
    version=subprocess.run([str(compiler),'-V'],env=env,capture_output=True,text=True,check=True).stdout.splitlines()[0]
    cases=[('join',None,None),('negative-wrap',('left<=limit(sum_l);','left<=sum_l[31:0];'),'tagged join arithmetic and clipping'),
        ('negative-ignore-tag',('wire matching=tags[0]==expected && tags[1]==expected && tags[2]==expected;','wire matching=1\'b1;'),'join protocol fault sticks and blocks admission')]
    runs=[]
    for name,mutation,assertion in cases:
        folder=out/name;folder.mkdir();(folder/'tmp').mkdir();env.update(TEMP=str(folder/'tmp'),TMP=str(folder/'tmp'),TMPDIR=str(folder/'tmp'));source=core
        if mutation:
            text=core.read_text(encoding='utf-8');require(text.count(mutation[0])==1,'single mutation site');source=folder/core.name;source.write_text(text.replace(*mutation),encoding='utf-8')
        print('RUN FRAME JOIN',name,flush=True)
        for command,logname in (([compiler,'-g2012','-s','sb_audio_frame_sum_tb','-o','join.vvp',source,bench],'compile.log'),([simulator,'join.vvp'],'simulation.log')):
            with (folder/logname).open('w') as log:code=subprocess.run([str(x) for x in command],cwd=folder,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=180).returncode
            logtext=(folder/logname).read_text()
            if mutation and logname=='simulation.log':require(code!=0 and assertion in logtext,'specific negative rejection: '+logtext[-3000:])
            else:require(code==0,logtext[-5000:])
        metrics={}
        if not mutation:
            require('PASS FRAME JOIN frames=4353 protocol_faults=4' in logtext,'complete bench coverage')
            with (folder/'trace.csv').open() as f:trace=list(csv.DictReader(f))
            require(len(trace)==4353,'all output frames')
            for i,row in enumerate(trace):
                row={k:int(v) for k,v in row.items()};require(row['frame']==i,'trace ordering')
                expected=i if i<4096 else i-4096 if i<4352 else 0
                require(row['tag']==expected,'independent frame index')
                for ch in ('l','r'):require(row['left' if ch=='l' else 'right']==max(-(1<<31),min((1<<31)-1,row['sum_'+ch])),'independent signed saturation')
            metrics=dict(output_frames=4353,random_skewed_frames=4096,continuous_frames=256,protocol_faults=4,tag_bits_tested=4,
                tag_wrap=True,one_frame_per_clock=True,reset_and_disable=True,independent_saturation=True)
        artifacts={f.name:sha(f) for f in folder.iterdir() if f.is_file() and f.suffix in ('.log','.csv','.sv')}
        runs.append(dict(name=name,result='rejected' if mutation else 'pass',assertion=assertion,metrics=metrics,artifact_hashes=artifacts))
    require(before=={f.relative_to(ROOT).as_posix():sha(f) for f in tracked} and binaries=={f.name:sha(f) for f in (compiler,simulator)},'sources and runtime unchanged')
    result=dict(result='pass',source_hashes=before,runs=runs,runtime=dict(version=version,package=package,binary_hashes=binaries),
        scope='isolated own frame collector, four-state functional simulation; no analog sources, fitting or timing simulation',board_test=False)
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8');print('PASS FRAME JOIN SUITE',flush=True)
if __name__=='__main__':main()
