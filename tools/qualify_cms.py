#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Validate pinned dual SAA1099 through logical ISA, including pitch rails."""
import argparse,json,os,shutil,subprocess
from pathlib import Path
from qualify_card import ROOT,sha,require
from build_cleanup import remove_compiler_cache
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--clocks',type=int,nargs='+',default=[50000000,28125000]);p.add_argument('--negative-controls',action='store_true')
    a=p.parse_args();out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'output under build');out.mkdir(parents=True,exist_ok=False)
    deps=ROOT/'build/mcu-deps';ref=ROOT/'reference/jtcores';manifest=json.loads((deps/'manifest.json').read_text())
    cms=json.loads((ROOT/'docs/cms-dependency.json').read_text())
    for name,digest in cms['files'].items():require(sha(ROOT/'reference/saa1099'/name)==digest,'CMS '+name)
    for rel,digest in manifest['sources'].items():require(sha(ref/rel)==digest,'JT8051 '+rel)
    for name,digest in manifest['generated'].items():require(sha(deps/name)==digest,'generated '+name)
    sources=sorted((ref/'modules/jt8051/hdl').glob('*.v'))+sorted((ROOT/'rtl/card').glob('*.sv'))+[
        ROOT/'reference/saa1099/saa1099.sv',ROOT/'rtl/mcu/sb_mcu_iram.sv',ROOT/'rtl/sb_dsp.sv',ROOT/'tests/sb_cms_tb.sv']
    tracked=sources+[Path(__file__),ROOT/'tools/qualify_card.py',ROOT/'tools/build_cleanup.py']
    before={x.relative_to(ROOT).as_posix():sha(x) for x in tracked}
    env=os.environ.copy();env['PATH']='C:/msys64/ucrt64/bin;C:/msys64/usr/bin;'+env['PATH']
    env['VERILATOR_ROOT']=(ROOT/'work/toolchain/ucrt64/share/verilator').as_posix()
    runs=[];negative=[]
    for label,clock,mutant in [(str(c),c,False) for c in a.clocks]+([('negative-clock',a.clocks[0],True)] if a.negative_controls else []):
        folder=out/label;folder.mkdir();(folder/'tmp').mkdir();env.update(TEMP=str(folder/'tmp'),TMP=str(folder/'tmp'),TMPDIR=str(folder/'tmp'))
        for name in manifest['generated']:shutil.copy2(deps/name,folder/name)
        selected=list(sources)
        if mutant:
            source=ROOT/'rtl/card/sb_cms_pair.sv';data=source.read_text();require(data.count('CMS_CLOCK_HZ=7159090')==1,'clock mutation site')
            local=folder/source.name;local.write_text(data.replace('CMS_CLOCK_HZ=7159090','CMS_CLOCK_HZ=8000000'));selected[selected.index(source)]=local
        commands=[
            ([ROOT/'work/toolchain/ucrt64/bin/verilator_bin.exe','--cc','--exe','--main','--timing','--assert','-DSIMULATION','-Wno-fatal',
                '--top-module','sb_cms_tb','--Mdir','obj_dir','-I'+folder.as_posix(),'-CFLAGS','-std=c++20 -D_GLIBCXX_USE_CXX11_ABI=0',f'-GCLOCK_HZ={clock}']+selected,'compile.log'),
            (['C:/msys64/ucrt64/bin/mingw32-make.exe','-C','obj_dir','-f','Vsb_cms_tb.mk','-j2'],'build.log'),
            ([folder/'obj_dir/Vsb_cms_tb.exe'],'simulation.log')]
        print('RUN CMS',label,flush=True)
        for command,logname in commands:
            with (folder/logname).open('w') as log:code=subprocess.run([str(x) for x in command],cwd=folder,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
            text=(folder/logname).read_text()
            if logname=='build.log':remove_compiler_cache(folder)
            if mutant and logname=='simulation.log':require(code!=0 and 'CMS 7.15909 MHz enable cadence' in text,text[-3000:])
            else:require(code==0,text[-6000:])
        if mutant:negative.append(dict(name='incorrect 8MHz CMS clock',result='rejected',mutant_sha256=sha(folder/'sb_cms_pair.sv')))
        else:
            require('PASS CMS' in text,'CMS pass marker')
            runs.append(dict(clock_hz=clock,result='pass',summary=next(x for x in text.splitlines() if x.startswith('PASS CMS')),trace_sha256=sha(folder/'trace.csv')))
            print(runs[-1]['summary'],flush=True)
    require(before=={x.relative_to(ROOT).as_posix():sha(x) for x in tracked},'sources unchanged')
    (out/'result.json').write_text(json.dumps(dict(result='pass',source_hashes=before,dependency=cms,runs=runs,
        negative_controls=negative,firmware_used=False,board_test=False,envelopes_qualified=False,analog_gain_qualified=False),indent=2)+'\n')
if __name__=='__main__':main()
