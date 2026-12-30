#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compile only the isolated MiSTer experiment, preserving the stable donor."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
from qualify_card import ROOT,sha,require


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--stage',type=Path,required=True)
    p.add_argument('--resume-fit',action='store_true',help='reuse verified mapping after a constraint-only correction')
    p.add_argument('--resume-sta',action='store_true',help='analyse an already fitted/assembled unchanged design')
    a=p.parse_args();stage=a.stage.resolve()
    require(stage.is_relative_to(ROOT/'build'),'only local experimental build')
    metadata=json.loads((stage/'snark-stage.json').read_text());stable=Path(metadata['stable_stage'])
    require(a.resume_fit or a.resume_sta or not (stage/'quartus-full.log').exists(),'fresh compilation required')
    sources={ROOT/name:digest for name,digest in metadata['standalone_sources'].items()}
    sources.update({ROOT/'rtl/analog'/p.name:sha(p) for p in (ROOT/'rtl/analog').glob('*.svh')})
    sources[ROOT/'synth/mister_snark.sdc']=sha(ROOT/'synth/mister_snark.sdc')
    sources.update({stage/name:digest for name,digest in metadata['source_manifest'].items()
        if name!='build_id.v' and Path(name).suffix.lower() in ('.sv','.v','.vh','.svh','.vhd','.hex','.mem','.mif','.uc')})
    for path,digest in sources.items():require(sha(path)==digest,'staged source '+str(path))
    for name,digest in metadata['baseline_source_hashes'].items():require(sha(stable/name)==digest,'stable baseline '+name)
    env=os.environ.copy();scratch=stage/'tmp';scratch.mkdir(exist_ok=a.resume_fit or a.resume_sta)
    env.update(TEMP=str(scratch),TMP=str(scratch),TMPDIR=str(scratch))
    print('COMPILE PCS86Snark; stable donor read-only; no board programming',flush=True)
    logfile=stage/('quartus-resume-sta.log' if a.resume_sta else 'quartus-resume-fit.log' if a.resume_fit else 'quartus-full.log')
    if a.resume_fit:
        require('Successful' in (stage/'output_files/PCS86Snark.map.summary').read_text(),'successful unchanged mapping')
    with logfile.open('w') as stream:
        if a.resume_sta:
            require('Successful' in (stage/'output_files/PCS86Snark.fit.summary').read_text(),'successful fitting')
            require('Quartus Prime Assembler was successful' in (stage/'output_files/PCS86Snark.asm.rpt').read_text(),'successful assembly')
            commands=[['C:/intelFPGA_lite/21.1/quartus/bin64/quartus_sta.exe','PCS86Snark','-c','PCS86Snark']]
        elif a.resume_fit:
            commands=[[f'C:/intelFPGA_lite/21.1/quartus/bin64/{module}.exe','--read_settings_files=on',
                '--write_settings_files=off','PCS86Snark','-c','PCS86Snark'] for module in ('quartus_fit','quartus_asm')]
            commands.append(['C:/intelFPGA_lite/21.1/quartus/bin64/quartus_sta.exe','PCS86Snark','-c','PCS86Snark'])
        else:commands=[['C:/intelFPGA_lite/21.1/quartus/bin64/quartus_sh.exe','--flow','compile','PCS86Snark']]
        for command in commands:
            code=subprocess.run(command,cwd=stage,env=env,stdout=stream,stderr=subprocess.STDOUT).returncode
            if code:break
    require(code==0,logfile.read_text()[-8000:])
    for path,digest in sources.items():require(sha(path)==digest,'source unchanged '+str(path))
    require(re.fullmatch(r'`define BUILD_DATE "\d{6}"\s*',(stage/'build_id.v').read_text()),'only generated build-date macro')
    for name,digest in metadata['baseline_source_hashes'].items():require(sha(stable/name)==digest,'stable source unchanged '+name)
    require(sha(stable/'output_files/PCS86Post.rbf')==metadata['stable_rbf_sha256'],'stable RBF unchanged')
    report=(stage/'output_files/PCS86Snark.map.rpt').read_text()
    # Elaboration messages deduplicate identical parameterizations. Count the
    # physical hierarchy table instead, including the two identical CMS chips.
    hierarchy={}
    for line in report.splitlines():
        fields=[part.strip() for part in line.split(';')][1:-1]
        if len(fields)>=3 and fields[-1]=='work' and fields[-3].startswith('|'):
            hierarchy.setdefault(fields[-2],set()).add(fields[-3])
    for name,count in (('jt8051',1),('channels',1),('saa1099',2),('KF8237',1),('KF8259',1)):
        require(len(hierarchy.get(name,set()))==count,'single shared engine/controller '+name)
    require(not hierarchy.get('sb_dsp') and not hierarchy.get('sb_card_audio'),'development engines absent')
    summary=(stage/'output_files/PCS86Snark.fit.summary').read_text()
    timing=(stage/'output_files/PCS86Snark.sta.summary').read_text()
    print(summary,flush=True);print(timing,flush=True)
    slacks=[float(value) for value in re.findall(r'^Slack\s*:\s*([\d.+-]+)',timing,re.M)]
    result=dict(result='compiled',fitter_run=True,board_test=False,firmware_dsp_embedded=False,
        timing_closed=bool(slacks) and min(slacks)>=0,worst_slack_ns=min(slacks) if slacks else None,
        private_host_bios_preserved=True,stable_rbf_sha256=metadata['stable_rbf_sha256'],
        experimental_rbf_sha256=sha(stage/'output_files/PCS86Snark.rbf'),
        source_hashes={str(path):digest for path,digest in sources.items()},
        stage_manifest_sha256=sha(stage/'snark-stage.json'),fit_summary=summary,timing_summary=timing,
        generated_build_id_sha256=sha(stage/'build_id.v'),
        elaboration_counts={name:len(hierarchy.get(name,set())) for name in ('jt8051','channels','saa1099','KF8237','KF8259')})
    (stage/'snark-build-result.json').write_text(json.dumps(result,indent=2)+'\n')


if __name__=='__main__':main()
