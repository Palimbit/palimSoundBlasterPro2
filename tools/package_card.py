#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Collect verified local card/CMS evidence; no firmware or reference source."""
import argparse,csv,json,re,shutil,zipfile
from pathlib import Path
from qualify_card import ROOT,sha,require

def read_verified(folder):
    result=json.loads((folder/'result.json').read_text());require(result['result']=='pass','suite pass')
    for rel,digest in result.get('source_hashes',result.get('sources',{})).items():
        require(sha(ROOT/rel)==digest,'source hash '+rel)
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--card',type=Path,default=ROOT/'build/card-qualified')
    p.add_argument('--cms',type=Path,default=ROOT/'build/cms-qualified')
    p.add_argument('--hdl',type=Path,default=ROOT/'build/hdl-card-final')
    p.add_argument('--area',type=Path,default=ROOT/'build/card-area-qualified')
    a=p.parse_args()
    for folder in (a.card,a.cms,a.hdl,a.area):require(folder.resolve().is_relative_to(ROOT/'build'),'local build')
    card=read_verified(a.card);cms=read_verified(a.cms);hdl=read_verified(a.hdl)
    require(len(card['runs'])==4 and len(card['negative_controls'])==2,'card matrix and negatives')
    require(len(cms['runs'])==2 and len(cms['negative_controls'])==1,'CMS matrix and negative')
    require(len(hdl['tests'])==6 and sum(t['result']=='rejected' for t in hdl['tests'])==2,'original HDL and negatives')
    require(all(x['result']=='rejected' for x in card['negative_controls']+cms['negative_controls']),'negative controls')
    require({(r['profile'],r['clock_hz']) for r in card['runs']}=={
        (s,c) for s in ('creative','anchor') for c in (50000000,28125000)},'both ROMs and clocks')
    require({r['clock_hz'] for r in cms['runs']}=={50000000,28125000},'CMS clocks')
    files=[];payloads=[]
    def collect(path,name):files.append((path,name))
    expected_capture=[0x35]+[0xca]*257+[0x80]*6+[0]*3+[255]*6
    for run in card['runs']:
        name=f"{run['profile']}-{run['clock_hz']}";folder=a.card/name
        require(sha(folder/'trace.csv')==run['trace_sha256'],'card trace hash')
        with (folder/'trace.csv').open(newline='') as f:rows=list(csv.DictReader(f))
        payload={k:[int(r['value']) for r in rows if r['event']==k] for k in
            ('adc_direct','adc_dma','midi_tx','midi_rx_wire','midi_rx_host')}
        require(payload['adc_direct']==list(range(256)),'all ADC codes')
        require(payload['adc_dma']==expected_capture,'every capture byte')
        require(payload['midi_tx']==[144,225,37,74,111],'every outgoing MIDI byte')
        require(payload['midi_rx_wire']==list(range(0,256,17))+[248],'serial RX stimulus')
        require(payload['midi_rx_host']==list(range(0,256,17)),'host MIDI RX ordering')
        payloads.append(payload)
        for file in ('trace.csv','simulation.log'):collect(folder/file,name+'-'+file)
    require(all(x==payloads[0] for x in payloads),'cross-firmware and cross-clock payload agreement')
    pitches=[]
    for run in cms['runs']:
        name=str(run['clock_hz']);folder=a.cms/name
        require(sha(folder/'trace.csv')==run['trace_sha256'],'CMS trace hash')
        with (folder/'trace.csv').open(newline='') as f:rows=list(csv.DictReader(f))
        require(len(rows)==48,'CMS pitch case count')
        for row in rows:
            half=(511-int(row['frequency']))<<(8-int(row['octave']))
            require(abs(int(row['half_a'])-half)<=1 and abs(int(row['half_b'])-half)<=1,'CMS documented divider')
        pitches.append(rows)
        for file in ('trace.csv','simulation.log'):collect(folder/file,'cms-'+name+'-'+file)
    require(pitches[0]==pitches[1],'CMS dividers agree across clocks')
    for suite,names in ((a.card,['negative-adc-oracle','negative-duplex']),(a.cms,['negative-clock'])):
        for name in names:collect(suite/name/'simulation.log',name+'.log')
    for test in hdl['tests']:collect(a.hdl/test['name']/'simulation.log','hdl-'+test['name']+'.log')
    area={}
    for target in ('cv','civ'):
        folder=a.area/target;manifest=json.loads((folder/'source_manifest.json').read_text())
        require(manifest['top']=='sb_card_isa' and manifest['firmware_used'] is False,'area top and no ROM')
        require(manifest['fitter_run'] is False and manifest['timing_closed'] is False,'no fitting claim')
        for rel,digest in manifest['sources'].items():require(sha(ROOT/rel)==digest,'synthesis source '+rel)
        report=(folder/'reports/sb_card_area.map.rpt').read_text()
        require('276027' not in report,'no ambiguous RAM warning')
        summary=(folder/'reports/sb_card_area.map.summary').read_text()
        require('Successful' in summary,'successful synthesis')
        pattern=r'Estimate of Logic utilization \(ALMs needed\)\s*;\s*([\d,]+)' if target=='cv' else r'Total logic elements\s*:\s*([\d,]+)'
        count=int(re.search(pattern,report if target=='cv' else summary).group(1).replace(',',''))
        area[target]=dict(logic=count,unit='estimated ALM' if target=='cv' else 'LE',
            registers=int(re.search(r'Total registers\s*:\s*(\d+)',summary).group(1)),manifest=manifest)
        collect(folder/'source_manifest.json',target+'-sources.json')
        collect(folder/'quartus.log',target+'-quartus.log')
        for file in ('sb_card_area.map.rpt','sb_card_area.map.summary'):collect(folder/'reports'/file,target+'-'+file)
    # Check historical evidence remains applicable to its separate modules.
    for target in ('cv','civ'):
        old=json.loads((ROOT/f'docs/profiles-evidence/{target}.sources.json').read_text())
        for rel,digest in old['sources'].items():require(sha(ROOT/rel)==digest,'historical source preserved '+rel)
    inventory=json.loads((ROOT/'docs/reference-inventory.json').read_text())
    for item in inventory['files']:
        require(sha(ROOT/'reference/snark-barker'/item['path'])==item['sha256'],'reference preserved '+item['path'])
    dependency=json.loads((ROOT/'docs/cms-dependency.json').read_text())
    for name,digest in dependency['files'].items():require(sha(ROOT/'reference/saa1099'/name)==digest,'unmodified CMS '+name)
    evidence=ROOT/'docs/card-evidence';evidence.mkdir(exist_ok=True)
    for source,name in files:shutil.copy2(source,evidence/name)
    card.update(cms_result='cms-validation.json',cross_clock_and_firmware_payloads_equal=True,
        area=area,original_hdl=hdl,evidence_hashes={name:sha(evidence/name) for _,name in files},
        original_reference_intact=True,historical_production_sources_unchanged=True)
    (ROOT/'docs/card-validation.json').write_text(json.dumps(card,indent=2)+'\n')
    (ROOT/'docs/cms-validation.json').write_text(json.dumps(cms,indent=2)+'\n')
    outputs=ROOT/'outputs';report=outputs/'Tarjeta-Digital.md';require(report.exists(),'finished report')
    paths=[ROOT/name for name in ('README.md','LICENSE','.gitignore')]
    for name in ('rtl','tests','tools','synth','docs','LICENSES','config'):
        paths += [x for x in (ROOT/name).rglob('*') if x.is_file() and '__pycache__' not in x.parts]
    archive=outputs/'snark-barker-fpga-tarjeta-digital.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for file in sorted(paths):
            require(file.suffix.lower() not in ('.hex','.bin','.mem','.exe','.wav','.voc','.s16','.sof','.rbf','.zip','.uc'),'excluded file '+str(file))
            z.write(file,file.relative_to(ROOT).as_posix())
        z.write(report,'CARD-REPORT.md')
    with zipfile.ZipFile(archive) as z:
        require(z.testzip() is None,'archive integrity')
        require(not any(x.startswith(('reference/','work/','build/')) for x in z.namelist()),'no dependency/reference/build/ROM')
    (outputs/'SHA256SUMS-tarjeta-digital.txt').write_text(f'{sha(archive)}  {archive.name}\n{sha(report)}  {report.name}\n')
    print('PASS package: payloads, hashes, reference, source preservation, synthesis and exclusions verified')
    print(json.dumps({k:{field:value for field,value in v.items() if field!='manifest'} for k,v in area.items()}))
    print(archive.name,archive.stat().st_size,'bytes')

if __name__=='__main__':main()
