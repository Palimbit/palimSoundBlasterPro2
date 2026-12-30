#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Consolidate current-source production evidence; never package firmware."""
import argparse
import json
from pathlib import Path
import re
from qualify_card import ROOT, sha, require


def read_result(folder):
    path=folder.resolve()/'result.json'
    require(path.is_relative_to(ROOT/'build'),'local build evidence')
    data=json.loads(path.read_text())
    require(data['result']=='pass','passed result '+str(path))
    hashes=data.get('source_hashes',data.get('sources',{}))
    require(hashes,'identified sources')
    for name,digest in hashes.items():
        require(sha(ROOT/name.replace('\\','/'))==digest,'current source '+name)
    return data,dict(path=path.relative_to(ROOT).as_posix(),sha256=sha(path))


def number(report,key):
    match=re.search(r'^;\s*'+re.escape(key)+r'\s*;\s*([\d,]+)\s*;',report,re.M)
    require(match is not None,'resource '+key)
    return int(match[1].replace(',',''))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('audio','card','intel-cv','intel-civ','area','basic'):
        p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args()
    results={};receipts={}
    for name in ('audio','card','intel_cv','intel_civ','area','basic'):
        results[name],receipts[name]=read_result(getattr(a,name))
    audio=results['audio'];card=results['card'];area=results['area']
    require(len(audio['runs'])==5 and audio['sample_error_lsb']==0,'five bit-exact cases')
    require(len(audio['negative_controls'])==2 and len(card['negative_controls'])==2,'four rejected controls')
    require(all(n['result']=='rejected' for result in (audio,card) for n in result['negative_controls']),'controls rejected')
    require(len(card['runs'])==3 and all(t['clock_hz']==50000000 for t in card['runs']),'three production configurations')
    require(len(area['runs'])==8 and not any(area[k] for k in ('fitter_run','timing_closed','board_test')),'eight area-only maps')
    for name,family in (('intel_cv','Cyclone V'),('intel_civ','Cyclone IV E')):
        result=results[name]
        require(result['intel_ram'] and result['device_family']==family,'vendor model '+family)
        require(result['source_hashes']==card['source_hashes'],'same production sources in four-state tests')
    sources={}
    for result in results.values():
        for name,digest in result.get('source_hashes',result.get('sources',{})).items():
            name=name.replace('\\','/')
            require(name not in sources or sources[name]==digest,'consistent source identity')
            sources[name]=digest
    maps=[]
    for item in area['runs']:
        folder=a.area.resolve()/f"{item['target']}-{item['top']}-{item['economy']}"
        report_path=folder/'reports/sb_production_area.map.rpt'
        require(sha(report_path)==item['report_sha256'],'area report identity')
        report=report_path.read_text()
        require('276027' not in report,'no ambiguous inferred RAM')
        is_card=item['top']=='sb_card_production'
        cpus=re.findall(r'Info \(12128\): Elaborating entity "jt8051" for hierarchy "([^"]+)"',report)
        require(len(cpus)==(1 if is_card else 0),'exactly one MCU in production')
        require('sb_dsp:' not in report and 'sb_card_audio:' not in report,'no development engines')
        if is_card:
            selected='sb_audio_economy' if item['economy'] else 'sb_audio_chain'
            other='sb_audio_chain' if item['economy'] else 'sb_audio_economy'
            elaborated=re.findall(r'Info \(12128\): Elaborating entity "([^"]+)"',report)
            require(elaborated.count(selected)==1 and other not in elaborated,'single selected audio path')
        fields=dict(target=item['target'],top=item['top'],economy=bool(item['economy']),
            registers=number(report,'Dedicated logic registers'),
            memory_bits=number(report,'Total block memory bits') if item['target']=='cv' else number(report,'Total memory bits'),
            jt8051_instances=len(cpus),report_sha256=sha(report_path))
        if item['target']=='cv':
            fields.update(estimated_alms=number(report,'Estimate of Logic utilization (ALMs needed)'),
                          dsp_blocks=number(report,'Total DSP Blocks'))
        else:
            fields.update(logic_elements=number(report,'Total logic elements'),
                          multiplier_9bit_elements=number(report,'Embedded Multiplier 9-bit elements'))
        maps.append(fields)
    summary=dict(result='pass',date='2026-10-24',scope='standalone one-MCU production composition at 50 MHz; no host integration',
        source_hashes=dict(sorted(sources.items())),evidence=receipts,
        firmware_file_hashes=card['firmware_file_hashes'],firmware_bytes_included=False,
        jt8051=card['jt8051'],audio=dict(runs=audio['runs'],negative_controls=audio['negative_controls'],
            sample_error_lsb=0,extra_latency_cycles='48*(GRID_HZ/PCM_HZ)+9',reference_source_timestamps_preserved=True),
        production=dict(runs=card['runs'],negative_controls=card['negative_controls'],
            menu='None / AdLib / Snark Barker, whole-machine cold reset',
            external_synthesizers=card['external_synthesizers']),
        intel_models={name:dict(family=results[name]['device_family'],library_sha256=results[name]['external_model_sha256'],
            runs=results[name]['runs']) for name in ('intel_cv','intel_civ')},
        basic_regression=results['basic']['tests'],area=maps,
        limits=['50 MHz production clock; detailed-path 28.125 MHz capture test exposed output_network.overrun',
            'No SD/OSD adapter or XT integration', 'OPL2/CMS engines, XT and platform audio excluded from area',
            'Engineering source scales remain uncalibrated to physical hardware',
            'No fitting, timing closure, DOS-on-board or board programming'],
        fitter_run=False,timing_closed=False,board_test=False)
    destination=ROOT/'docs/production-validation.json'
    destination.write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('PASS production evidence; current sources verified; eight disaggregated synthesis maps')
    for item in maps:print(json.dumps(item))


if __name__=='__main__':main()
