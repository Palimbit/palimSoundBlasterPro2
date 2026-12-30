#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Collect current profile/MCU/HDL evidence and package authored files only."""
import argparse,hashlib,json,re,shutil,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--profiles',type=Path,default=ROOT/'build/profiles-final')
p.add_argument('--mcu',type=Path,default=ROOT/'build/mcu-menu-final')
p.add_argument('--hdl',type=Path,default=ROOT/'build/hdl-menu-final')
p.add_argument('--area',type=Path,default=ROOT/'build/profiles-area-final')
a=p.parse_args()
sha=lambda x:hashlib.sha256(x.read_bytes()).hexdigest()
evidence=ROOT/'docs/profiles-evidence';evidence.mkdir(exist_ok=True)
def verify_sources(items):
    for rel,expected in items.items():assert sha(ROOT/rel)==expected,rel
profile_result=json.loads((a.profiles/'result.json').read_text())
assert profile_result['result']=='pass' and len(profile_result['tests'])==5
verify_sources(profile_result['sources'])
for case in profile_result['tests']:
    shutil.copy2(a.profiles/case['name']/'simulation.log',evidence/(case['name']+'.log'))
mcu=[]
for name in ('anchor-50','anchor-28','creative-50','creative-28','negative-irq','negative-movx'):
    result=json.loads((a.mcu/name/'result.json').read_text())
    assert result['result']==('negative-rejected' if name.startswith('negative') else 'pass')
    verify_sources(result['source_hashes']);mcu.append(result)
    shutil.copy2(a.mcu/name/'simulation.log',evidence/('mcu-'+name+'.log'))
hdl=json.loads((a.hdl/'result.json').read_text());assert hdl['result']=='pass' and len(hdl['tests'])==6
verify_sources(hdl['sources'])
for case in hdl['tests']:
    shutil.copy2(a.hdl/case['name']/'simulation.log',evidence/('hdl-'+case['name']+'.log'))
resources={}
for target in ('cv','civ'):
    folder=a.area/target
    manifest=json.loads((folder/'source_manifest.json').read_text())
    assert manifest['top']=='sb_profiles' and manifest['firmware_used'] is False
    verify_sources(manifest['sources'])
    summary=(folder/'reports/sb_mcu_area.map.summary').read_text()
    report=(folder/'reports/sb_mcu_area.map.rpt').read_text()
    log=(folder/'quartus.log').read_text()
    assert 'Status : Successful' in summary
    assert 'Warning (276027)' not in log,'Read-during-write warning must not recur'
    number=lambda label:int(re.search(re.escape(label)+r'\s*:\s*([\d,]+)',summary).group(1).replace(',',''))
    logic=(int(re.search(r'Estimate of Logic utilization \(ALMs needed\)\s*;\s*([\d,]+)',report).group(1).replace(',',''))
        if target=='cv' else number('Total logic elements'))
    memory=number('Total block memory bits' if target=='cv' else 'Total memory bits')
    assert memory==0,'IRAM must be implemented in logic'
    resources[target]=dict(top='sb_profiles',logic=logic,unit='estimated ALMs' if target=='cv' else 'synthesis LEs',
        registers=number('Total registers'),block_memory_bits=memory,
        arithmetic_blocks=number('Total DSP Blocks' if target=='cv' else 'Embedded Multiplier 9-bit elements'),
        arithmetic_unit='DSP blocks' if target=='cv' else '9-bit multiplier elements',
        program_rom_included=False,warning_276027_present=False,fitted=False,timing_closed=False)
    for ext in ('summary','rpt'):
        shutil.copy2(folder/f'reports/sb_mcu_area.map.{ext}',evidence/f'{target}.map.{ext}')
    shutil.copy2(folder/'source_manifest.json',evidence/f'{target}.sources.json')
result=dict(profiles=profile_result,mcu_regression=mcu,hdl_regression=hdl,synthesis=resources,
    menu_integrated_in_fpgaMach=False,requires_machine_cold_reset=True,physical_test=False)
(ROOT/'docs/profiles-validation.json').write_text(json.dumps(result,indent=2)+'\n')
outputs=ROOT/'outputs';report=outputs/'Menu-DSP.md';assert report.exists()
paths=[ROOT/x for x in ('README.md','LICENSE','.gitignore')]
for folder in ('rtl','tests','tools','synth','docs','LICENSES','config'):
    paths+=[x for x in (ROOT/folder).rglob('*') if x.is_file() and '__pycache__' not in x.parts]
archive=outputs/'snark-barker-fpga-perfiles.zip'
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
    for path in sorted(paths):
        assert path.suffix.lower() not in ('.hex','.bin','.mem','.exe','.wav','.sof','.rbf','.zip','.uc')
        z.write(path,path.relative_to(ROOT).as_posix())
    z.write(report,'PROFILES-REPORT.md')
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    assert not any(name.startswith(('reference/','work/','build/')) for name in z.namelist())
(outputs/'SHA256SUMS-perfiles.txt').write_text(f'{sha(archive)}  {archive.name}\n{sha(report)}  {report.name}\n')
print(json.dumps(resources,indent=2));print('Verified and packaged:',archive.name)
