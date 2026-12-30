#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Private full-card digital qualification, with external OPL/CMS bus models."""
import argparse,hashlib,json,os,shutil,subprocess
from pathlib import Path
from firmware_identity import load_hex
from build_cleanup import remove_compiler_cache
ROOT=Path(__file__).resolve().parents[1]
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def require(ok,message):
    if not ok:raise RuntimeError(message)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--creative',type=Path,required=True)
    p.add_argument('--anchor',type=Path,default=ROOT/'reference/snark-barker/firmware/sb.hex')
    p.add_argument('--clocks',type=int,nargs='+',default=[50000000,28125000])
    p.add_argument('--negative-controls',action='store_true')
    a=p.parse_args();out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'output under build')
    out.mkdir(parents=True,exist_ok=False)
    env=os.environ.copy();env['PATH']='C:/msys64/ucrt64/bin;C:/msys64/usr/bin;'+env['PATH']
    env['VERILATOR_ROOT']=(ROOT/'work/toolchain/ucrt64/share/verilator').as_posix()
    ref=ROOT/'reference/jtcores';deps=ROOT/'build/mcu-deps'
    manifest=json.loads((deps/'manifest.json').read_text())
    cms=json.loads((ROOT/'docs/cms-dependency.json').read_text())
    for name,digest in cms['files'].items():require(sha(ROOT/'reference/saa1099'/name)==digest,'CMS '+name)
    for rel,digest in manifest['sources'].items():require(sha(ref/rel)==digest,'JT8051 source '+rel)
    for name,digest in manifest['generated'].items():require(sha(deps/name)==digest,'generated '+name)
    sources=sorted((ref/'modules/jt8051/hdl').glob('*.v'))+sorted((ROOT/'rtl/card').glob('*.sv'))+[
        ROOT/'rtl/mcu/sb_mcu_iram.sv',ROOT/'rtl/sb_dsp.sv',ROOT/'reference/saa1099/saa1099.sv',ROOT/'tests/sb_card_tb.sv']
    tracked=sources+[Path(__file__),ROOT/'tools/firmware_identity.py',ROOT/'tools/build_cleanup.py']
    before={x.relative_to(ROOT).as_posix():sha(x) for x in tracked}
    def run(command,folder,log,expected=None):
        with (folder/log).open('w') as stream:
            code=subprocess.run([str(x) for x in command],cwd=folder,env=env,
                stdout=stream,stderr=subprocess.STDOUT).returncode
        text=(folder/log).read_text()
        require((code!=0 and expected in text) if expected else code==0,text[-6000:])
        return text
    def compile_test(clock,label,mutation=None):
        folder=out/label;folder.mkdir();(folder/'tmp').mkdir()
        env.update(TEMP=str(folder/'tmp'),TMP=str(folder/'tmp'),TMPDIR=str(folder/'tmp'))
        for name in manifest['generated']:shutil.copy2(deps/name,folder/name)
        selected=list(sources)
        if mutation:
            source,old,new=mutation;data=source.read_text();require(data.count(old)==1,'mutation site')
            target=folder/source.name;target.write_text(data.replace(old,new));selected[selected.index(source)]=target
        run([ROOT/'work/toolchain/ucrt64/bin/verilator_bin.exe','--cc','--exe','--main','--timing','--assert',
             '-DSIMULATION','-Wno-fatal','--top-module','sb_card_tb','--Mdir','obj_dir','-I'+folder.as_posix(),
             '-CFLAGS','-std=c++20 -D_GLIBCXX_USE_CXX11_ABI=0',f'-GCLOCK_HZ={clock}']+selected,folder,'compile.log')
        run(['C:/msys64/ucrt64/bin/mingw32-make.exe','-C','obj_dir','-f','Vsb_card_tb.mk','-j2'],folder,'build.log')
        remove_compiler_cache(folder);return folder/'obj_dir/Vsb_card_tb.exe'
    def inputs(folder,rom):
        folder.mkdir();image=load_hex(rom)
        (folder/'program.mem').write_text(''.join(f'{image.get(i,255):02x}\n' for i in range(4096)))
        shutil.copy2(deps/'jt8051.uc',folder/'jt8051.uc')
    runs=[];negative=[];first=None
    for clock in a.clocks:
        executable=compile_test(clock,f'compile-{clock}')
        if first is None:first=executable
        for profile,minor,rom in [('creative',2,a.creative),('anchor',1,a.anchor)]:
            folder=out/f'{profile}-{clock}';inputs(folder,rom);print('RUN CARD',profile,clock,flush=True)
            log=run([executable,f'+MINOR={minor}'],folder,'simulation.log')
            require('PASS CARD' in log,'pass marker')
            result=dict(profile=profile,clock_hz=clock,firmware_file_sha256=sha(rom),result='pass',
                summary=next(x for x in log.splitlines() if x.startswith('PASS CARD')),trace_sha256=sha(folder/'trace.csv'))
            runs.append(result);print(result['summary'],flush=True)
    if a.negative_controls:
        folder=out/'negative-adc-oracle';inputs(folder,a.creative)
        run([first,'+BAD_ADC=1'],folder,'simulation.log','capture DMA returns ADC sample')
        negative.append(dict(name='wrong ADC expectation',result='rejected'))
        mutation=(ROOT/'rtl/card/sb_card_bridge.sv','wire dma_input=dma_transfer && !dma_from_device;',
            'wire dma_input=dma_transfer;')
        executable=compile_test(a.clocks[0],'compile-negative-duplex',mutation)
        folder=out/'negative-duplex';inputs(folder,a.creative)
        run([executable],folder,'simulation.log','capture DMA never injects a DSP command')
        negative.append(dict(name='capture ack incorrectly writes DSP input mailbox',result='rejected',
            mutant_sha256=sha(out/'compile-negative-duplex/sb_card_bridge.sv')))
    require(before=={x.relative_to(ROOT).as_posix():sha(x) for x in tracked},'sources unchanged')
    result=dict(result='pass',source_hashes=before,generated_hashes=manifest['generated'],runs=runs,
        negative_controls=negative,opl_and_cms='external bus models, synthesis engines excluded',
        analog_model='ideal unsigned comparator; no analog filters or measured gain',board_test=False)
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    print('PASS CARD QUALIFICATION',flush=True)
if __name__=='__main__':main()
