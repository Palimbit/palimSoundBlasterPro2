#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Validate inferred RAM settings and the installed Intel functional RAM model."""
import argparse,json,os,re,subprocess
from pathlib import Path
from qualify_card import ROOT,sha,require

def memory_parameters(report,side):
    marker='; Parameter Settings for Inferred Entity Instance: altsyncram:history_'+side+'_rtl_0 ;'
    require(report.count(marker)==1,'single history RAM parameter section')
    section=report.split(marker,1)[1].split('Note: In order',1)[0]
    return {k.strip():v.strip() for k,v in re.findall(r'^;\s*([A-Z][A-Z0-9_]*)\s*;\s*([^;\n]+)\s*;',section,re.M)}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'local output');out.mkdir(parents=True,exist_ok=False)
    vendor=Path('C:/intelFPGA_lite/21.1/quartus/eda/sim_lib/altera_mf.v');bench=ROOT/'tests/sb_decimator_ram_tb.sv'
    tracked=[Path(__file__),bench,ROOT/'rtl/analog/sb_audio_decimator.sv',ROOT/'tools/build_cleanup.py',ROOT/'tools/qualify_card.py']
    before={p.relative_to(ROOT).as_posix():sha(p) for p in tracked};vendor_before=sha(vendor);contracts={}
    for target in ('cv','civ'):
        for d,depth in ((2,128),(4,256),(8,512)):
            folder=ROOT/f'build/audio-decimator-area/{target}-{d}';report=folder/'reports/sb_audio_decimator_area.map.rpt';text=report.read_text()
            require('276027' not in text,'no ambiguous RAM warning');parameters={}
            for side in ('left','right'):
                params=memory_parameters(text,side)
                expected=dict(OPERATION_MODE='DUAL_PORT',WIDTH_A='32',WIDTH_B='32',NUMWORDS_A=str(depth),NUMWORDS_B=str(depth),
                    ADDRESS_REG_B='CLOCK1' if target=='civ' else 'CLOCK0',RDCONTROL_REG_B='CLOCK1' if target=='civ' else 'CLOCK0',
                    OUTDATA_REG_B='UNREGISTERED',READ_DURING_WRITE_MODE_MIXED_PORTS='DONT_CARE',INIT_FILE='UNUSED')
                for key,value in expected.items():require(params[key]==value,'RAM configuration '+key)
                parameters[side]=expected
            contracts[f'{target}-{d}']=dict(parameters=parameters,report_sha256=sha(report),source_manifest_sha256=sha(folder/'sources.json'))
    (out/'inputs.json').write_text(json.dumps(dict(source_hashes=before,external_model_path=str(vendor),external_model_sha256=vendor_before,contracts=contracts),indent=2)+'\n',encoding='utf-8')
    runtime=ROOT/'work/icarus/ucrt64/bin';compiler=runtime/'iverilog.exe';simulator=runtime/'vvp.exe'
    package=json.loads((ROOT/'work/icarus/package.json').read_text(encoding='utf-8'))
    require(package['sha256']=='fd4d7d7cb60cda1eb437f5476673503d92964cf47ce6c11b460eb3bd05c43582','verified isolated Icarus package')
    runtime_hashes={p.name:sha(p) for p in (compiler,simulator)}
    env=os.environ.copy();env['PATH']=str(runtime)+';C:/msys64/ucrt64/bin;C:/msys64/usr/bin;'+env['PATH'];runs=[]
    version=subprocess.run([str(compiler),'-V'],env=env,capture_output=True,text=True,check=True).stdout.splitlines()[0]
    for negative in (False,True):
        name='negative-extra-register' if negative else 'vendor-equivalence';folder=out/name;folder.mkdir();(folder/'tmp').mkdir();env.update(TEMP=str(folder/'tmp'),TMP=str(folder/'tmp'),TMPDIR=str(folder/'tmp'))
        print('RUN RAM MODEL',name,flush=True)
        commands=[([compiler,'-g2012','-s','sb_decimator_ram_tb','-o','vendor.vvp']+(['-Psb_decimator_ram_tb.REGISTERED_OUTPUT=1'] if negative else [])+[bench,vendor],'compile.log'),
            ([simulator,'vendor.vvp'],'simulation.log')]
        for command,logname in commands:
            with (folder/logname).open('w') as log:code=subprocess.run([str(x) for x in command],cwd=folder,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=180).returncode
            if negative and logname=='simulation.log':require(code!=0 and 'vendor RAM one-edge read equivalence' in (folder/logname).read_text(),'latency mismatch rejected')
            else:require(code==0,(folder/logname).read_text()[-6000:])
        runs.append(dict(name=name,result='rejected' if negative else 'pass',log_sha256=sha(folder/'simulation.log')))
    require(before=={p.relative_to(ROOT).as_posix():sha(p) for p in tracked} and vendor_before==sha(vendor) and runtime_hashes=={p.name:sha(p) for p in (compiler,simulator)},'owned and external sources unchanged')
    (out/'result.json').write_text(json.dumps(dict(result='pass',source_hashes=before,contracts=contracts,external_model_path=str(vendor),external_model_sha256=vendor_before,
        external_model_distributed=False,runs=runs,runtime=dict(version=version,package=package,binary_hashes=runtime_hashes),scope='inferred configuration + installed altsyncram functional read contract in four-state Icarus; no full post-map or timing simulation',
        compared_configurations=6,reads_per_configuration=5461,fitter_run=False,board_test=False),indent=2)+'\n',encoding='utf-8')
if __name__=='__main__':main()
