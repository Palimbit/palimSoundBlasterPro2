#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify current inputs and summarize the current MiSTer fitting and oracles.

Needs docs/mister-integration-validation.json, the receipt of the first fit
that package_mister.py writes. That receipt is not distributed.
"""
import argparse
import json
from pathlib import Path
import re
from qualify_card import ROOT,sha,require


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('stage','audio','oracles','native','reference','dma','regression'):
        p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args();stage=a.stage.resolve()
    meta=json.loads((stage/'snark-stage.json').read_text())
    build=json.loads((stage/'snark-build-result.json').read_text())
    receipts={}
    for name in ('audio','oracles','native','reference','dma','regression'):
        path=getattr(a,name).resolve()/'result.json';data=json.loads(path.read_text())
        require(data['result']=='pass',name+' pass')
        for file,digest in data.get('source_hashes',data.get('sources',{})).items():
            require(sha(ROOT/file)==digest,name+' current source '+file)
        for file,digest in data.get('external_sources',{}).items():
            require(sha(Path(file))==digest,name+' external source '+file)
        receipts[name]=dict(path=path.relative_to(ROOT).as_posix(),sha256=sha(path),evidence=data)
    for name in ('audio','oracles','native'):
        controls=receipts[name]['evidence']['negative_controls']
        require(len(controls)==2 and all(x['result']=='rejected' for x in controls),name+' negative controls')
    require(receipts['dma']['evidence']['native_receipt_sha256']==receipts['native']['sha256'],'DMA native identity')
    require(any('min=4 max=5' in text for text in receipts['oracles']['evidence']['summaries']),
            'actual MCU clock-enable qualification')
    for file,digest in build['source_hashes'].items():require(sha(Path(file))==digest,'compiled source '+file)
    stable=Path(meta['stable_stage'])
    for file,digest in meta['baseline_source_hashes'].items():require(sha(stable/file)==digest,'stable source '+file)
    require(sha(stable/'output_files/PCS86Post.rbf')==meta['stable_rbf_sha256'],'stable RBF')
    rbf=stage/'output_files/PCS86Snark.rbf'
    require(sha(rbf)==build['experimental_rbf_sha256'],'experimental RBF')
    previous=ROOT/'docs/mister-integration-validation.json'
    previous_data=json.loads(previous.read_text())
    original=previous_data['compilation']['result']['source_hashes']
    reference_files=['sb_audio_chain.sv','sb_audio_fine_sources.sv','sb_audio_output.sv','sb_audio_decimator.sv']
    frozen={}
    for name in reference_files:
        path=ROOT/'rtl/analog'/name;digest=original[str(path)]
        require(sha(path)==digest,'unchanged reference '+name);frozen[path.relative_to(ROOT).as_posix()]=digest
    hierarchy={}
    for line in (stage/'output_files/PCS86Snark.map.rpt').read_text().splitlines():
        fields=[part.strip() for part in line.split(';')][1:-1]
        if len(fields)>=3 and fields[-1]=='work' and fields[-3].startswith('|'):
            hierarchy.setdefault(fields[-2],set()).add(fields[-3])
    audio_engines={name:len(hierarchy.get(name,set())) for name in (
        'sb_audio_economy','sb_audio_chain','sb_audio_mac_pipeline','sb_audio_decimator_serial',
        'sb_dsp_event_filter_pipelined','sb_opl_prefilter_pipelined','sb_cms_prefilter_pipelined')}
    require(audio_engines['sb_audio_economy']==1 and audio_engines['sb_audio_chain']==0,
            'one selected economy route, reference absent from fitting')
    timing={}
    for kind,value in re.findall(r'Type\s*:\s*(Setup|Hold|Recovery|Removal|Minimum Pulse Width)[^\n]*\nSlack\s*:\s*([\d.+-]+)',build['timing_summary']):
        timing[kind]=min(timing.get(kind,float('inf')),float(value))
    require(len(timing)==5,'all timing categories')
    sound_setup=re.search(r"Type\s*:\s*Setup 'FPGA_CLK2_50'\nSlack\s*:\s*([\d.+-]+)",build['timing_summary'])
    require(sound_setup is not None,'sound clock setup margin')
    resources={}
    for key,label in (('alm','Logic utilization (in ALMs)'),('ram_blocks','Total RAM Blocks'),('dsp','Total DSP Blocks')):
        match=re.search(re.escape(label)+r'\s*:\s*([\d,]+)\s*/\s*([\d,]+)',build['fit_summary'])
        require(match is not None,'fit resource '+key)
        resources[key]=dict(used=int(match[1].replace(',','')),capacity=int(match[2].replace(',','')))
    reports={name:sha(stage/name) for name in ('output_files/PCS86Snark.map.rpt',
        'output_files/PCS86Snark.fit.rpt','output_files/PCS86Snark.fit.summary',
        'output_files/PCS86Snark.asm.rpt','output_files/PCS86Snark.sta.rpt',
        'output_files/PCS86Snark.sta.summary','snark-setup-paths.rpt',
        'snark-recovery-paths.rpt','snark-reset-targets.rpt','snark-mcu-tick-targets.rpt')}
    sta_report=(stage/'output_files/PCS86Snark.sta.rpt').read_text()
    unconstrained={}
    for kind in ('Input','Output'):
        match=re.search(r'; Unconstrained '+kind+r' Ports\s*;\s*(\d+)',sta_report)
        require(match is not None,'platform I/O timing coverage '+kind)
        unconstrained[kind.lower()+'_ports']=int(match[1])
    reset_targets=(stage/'snark-reset-targets.rpt').read_text()
    require('endpoints: 10' in reset_targets,'exact reset exception endpoints')
    audio_logs={}
    for path in sorted(a.audio.resolve().glob('*/simulation.log')):
        lines=[x for x in path.read_text().splitlines() if x.startswith('PASS PIPELINE')]
        if lines:audio_logs[path.parent.name]=dict(sha256=sha(path),summary=lines[0])
    require(len(audio_logs)==5,'five branch/PCM cases')
    tools=[Path(__file__),ROOT/'tools/prepare_audio_fine.py',ROOT/'tools/report_mister_timing.tcl',
        ROOT/'tools/build_mister.py',ROOT/'synth/production_area.tcl',
        ROOT/'config/mister-integration.json',ROOT/'config/fidelity-scope.json']
    result=dict(schema='snark-mister-timing-v1',date='2026-10-24',
        result='pass' if build['timing_closed'] else 'timing-open',
        previous_evidence=dict(path=previous.relative_to(ROOT).as_posix(),sha256=sha(previous)),
        compilation=build,stage_manifest_sha256=sha(stage/'snark-stage.json'),
        baseline_source_hashes=meta['baseline_source_hashes'],resources=resources,
        timing_min_slack_ns=timing,sound_clock_setup_ns=float(sound_setup[1]),
        platform_unconstrained=unconstrained,report_sha256=reports,
        reset_exception_targets=reset_targets,mcu_tick_targets=(stage/'snark-mcu-tick-targets.rpt').read_text(),unchanged_reference_hashes=frozen,
        audio_branch_results=audio_logs,audio_engines=audio_engines,simulations=receipts,
        mcu_timing_contract=dict(clock_hz=50000000,oscillator_hz=12000000,
            minimum_tick_gap=4,maximum_tick_gap=5,setup_cycles=2,hold_correction_cycles=1,
            scope='CPU and functional IRAM/MOVX registers only; external interfaces and clear sequencer single-cycle'),
        tooling_source_hashes={path.relative_to(ROOT).as_posix():sha(path) for path in tools},
        rbf_local_path=rbf.relative_to(ROOT).as_posix(),rbf_bytes=rbf.stat().st_size,
        firmware_dsp_embedded=False,private_host_bios_preserved=True,public_release=False,
        board_test=False,full_machine_dos_simulation=False,
        scope='constrained-path timing is separate from remaining platform I/O constraints and physical board qualification')
    (ROOT/'docs/mister-timing-validation.json').write_text(json.dumps(result,indent=2)+'\n')
    print(result['result'],resources,timing)


if __name__=='__main__':main()
