#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Four-state event-collision, ideal mute and overload/reset DSP filter checks."""
import argparse,json,os,subprocess
from pathlib import Path
from qualify_card import ROOT,sha,require
from qualify_audio_aperture import rows
from dsp_event_model import Model,segments,crosscheck,emit,np

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'local output');out.mkdir(parents=True,exist_ok=False)
    bench=ROOT/'tests/sb_audio_chain_contract_tb.sv';sources=[ROOT/'rtl/analog'/n for n in ('sb_audio_chain.sv','sb_audio_output.sv','sb_audio_fine_sources.sv','sb_audio_fast_aperture.sv','sb_audio_frame_sum.sv','sb_audio_decimator.sv','sb_audio_normalize.sv')]
    tracked=sources+[bench,Path(__file__)]+list((ROOT/'rtl/analog').glob('*.svh'));before={f.relative_to(ROOT).as_posix():sha(f) for f in tracked}
    (out/'inputs.json').write_text(json.dumps(dict(source_hashes=before),indent=2)+'\n',encoding='utf-8')
    runtime=ROOT/'work/icarus/ucrt64/bin';compiler=runtime/'iverilog.exe';simulator=runtime/'vvp.exe'
    package=json.loads((ROOT/'work/icarus/package.json').read_text(encoding='utf-8'));binaries={f.name:sha(f) for f in (compiler,simulator)}
    require(package['sha256']=='fd4d7d7cb60cda1eb437f5476673503d92964cf47ce6c11b460eb3bd05c43582','identified Icarus package')
    env=os.environ.copy();env['PATH']=str(runtime)+';C:/msys64/ucrt64/bin;C:/msys64/usr/bin;'+env['PATH'];runs=[]
    version=subprocess.run([str(compiler),'-V'],env=env,capture_output=True,text=True,check=True).stdout.splitlines()[0]
    for clock in (50000000,28125000):
        for rate in (48000,):
            folder=out/f'{clock}-{rate}';folder.mkdir();(folder/'tmp').mkdir();env.update(TEMP=str(folder/'tmp'),TMP=str(folder/'tmp'),TMPDIR=str(folder/'tmp'));print('RUN CHAIN CONTRACT',clock,rate,flush=True)
            for command,logname in (([compiler,'-g2012','-s','sb_audio_chain_contract_tb','-I'+str(ROOT/'rtl/analog'),f'-Psb_audio_chain_contract_tb.CLOCK_HZ={clock}','-o','event.vvp',bench]+sources,'compile.log'),([simulator,'event.vvp'],'simulation.log')):
                with (folder/logname).open('w') as log:code=subprocess.run([str(x) for x in command],cwd=folder,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=300).returncode
                require(code==0,(folder/logname).read_text()[-5000:])
            require('PASS CHAIN CONTRACT' in (folder/'simulation.log').read_text(),'complete contract pass marker')
            runs.append(dict(name=folder.name,result='pass',clock_hz=clock,artifact_hashes={f.name:sha(f) for f in folder.iterdir() if f.suffix=='.log'}))
    require(before=={f.relative_to(ROOT).as_posix():sha(f) for f in tracked} and binaries=={f.name:sha(f) for f in (compiler,simulator)},'source and tool identities')
    (out/'result.json').write_text(json.dumps(dict(result='pass',source_hashes=before,runs=runs,runtime=dict(version=version,package=package,binary_hashes=binaries),firmware_used=False,board_test=False),indent=2)+'\n',encoding='utf-8')
if __name__=='__main__':main()
