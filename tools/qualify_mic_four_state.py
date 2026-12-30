#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Four-state execution of microphone epochs and exact-state analysis."""
import argparse,json,os,subprocess
from pathlib import Path
from qualify_card import ROOT,sha,require
from qualify_mic_linear import analyze
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args();out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'local output');out.mkdir(parents=True,exist_ok=False)
    sources=[ROOT/n for n in ('rtl/analog/sb_mic_linear.sv','rtl/analog/sb_audio_fast_aperture.sv','tests/sb_mic_linear_tb.sv')]
    tracked=sources+[ROOT/'rtl/analog/sb_mic_linear_coeffs.svh',ROOT/'tools/qualify_mic_linear.py',ROOT/'tools/mic_model.py',Path(__file__)];before={p.relative_to(ROOT).as_posix():sha(p) for p in tracked}
    (out/'inputs.json').write_text(json.dumps(dict(source_hashes=before),indent=2)+'\n',encoding='utf-8');runtime=ROOT/'work/icarus/ucrt64/bin';compiler=runtime/'iverilog.exe';vvp=runtime/'vvp.exe';tools={str(p):sha(p) for p in (compiler,vvp)}
    env=os.environ.copy();env['PATH']=str(runtime)+';C:/msys64/ucrt64/bin;C:/msys64/usr/bin;'+env['PATH'];runs=[]
    for clock in (50000000,28125000):
        folder=out/str(clock);folder.mkdir();(folder/'tmp').mkdir();env.update(TEMP=str(folder/'tmp'),TMP=str(folder/'tmp'),TMPDIR=str(folder/'tmp'));print('FOUR STATE MIC',clock,flush=True)
        for command,name in (([compiler,'-g2012','-s','sb_mic_linear_tb','-I'+str(ROOT/'rtl/analog'),f'-Psb_mic_linear_tb.CLOCK_HZ={clock}','-o','mic.vvp']+sources,'compile.log'),([vvp,'mic.vvp'],'simulation.log')):
            with (folder/name).open('w') as log:code=subprocess.run(list(map(str,command)),cwd=folder,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=300).returncode
            require(code==0,(folder/name).read_text()[-4000:])
        analysis=analyze(folder,clock);runs.append(dict(name=str(clock),clock_hz=clock,result='pass',analysis=analysis,artifact_hashes={p.name:sha(p) for p in folder.iterdir() if p.suffix in ('.csv','.log')}))
    require(before=={p.relative_to(ROOT).as_posix():sha(p) for p in tracked},'four-state mic sources unchanged')
    (out/'result.json').write_text(json.dumps(dict(result='pass',source_hashes=before,tools=tools,runs=runs),indent=2)+'\n',encoding='utf-8')
if __name__=='__main__':main()
