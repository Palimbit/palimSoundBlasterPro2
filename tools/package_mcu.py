#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Package the MCU alternative and textual evidence, excluding firmware/tools."""
import argparse,hashlib,json,re,shutil,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
if (ROOT/'rtl/sb_profiles.sv').exists():
    raise SystemExit('Use tools/package_profiles.py for the current selector revision; the prior MCU ZIP is preserved in outputs/.')
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--tests',type=Path,default=ROOT/'build/mcu-final')
p.add_argument('--area',type=Path,default=ROOT/'build/mcu-area-final')
a=p.parse_args()
sha=lambda x:hashlib.sha256(x.read_bytes()).hexdigest()
evidence=ROOT/'docs/mcu-evidence';evidence.mkdir(exist_ok=True)
tests=[]
for label in ('anchor-50','anchor-28','creative-50','creative-28','negative-irq','negative-movx'):
    folder=a.tests/label
    result=json.loads((folder/'result.json').read_text())
    assert result['result']==('negative-rejected' if label.startswith('negative') else 'pass')
    for rel,value in result['source_hashes'].items():
        assert sha(ROOT/rel)==value,f'Source changed after simulation: {rel}'
    shutil.copy2(folder/'simulation.log',evidence/f'{label}.log')
    tests.append(result)
resources={}
for target in ('cv','civ'):
    folder=a.area/target
    manifest=json.loads((folder/'source_manifest.json').read_text())
    for rel,value in manifest['sources'].items():
        assert sha(ROOT/rel)==value,f'Source changed after synthesis: {rel}'
    summary=(folder/'reports/sb_mcu_area.map.summary').read_text()
    report=(folder/'reports/sb_mcu_area.map.rpt').read_text()
    assert 'Status : Successful' in summary
    for ext in ('rpt','summary'):
        shutil.copy2(folder/f'reports/sb_mcu_area.map.{ext}',evidence/f'{target}.map.{ext}')
    shutil.copy2(folder/'source_manifest.json',evidence/f'{target}.sources.json')
    number=lambda label:int(re.search(re.escape(label)+r'\s*:\s*([\d,]+)',summary).group(1).replace(',',''))
    logic=(int(re.search(r'Estimate of Logic utilization \(ALMs needed\)\s*;\s*([\d,]+)',report).group(1).replace(',',''))
           if target=='cv' else number('Total logic elements'))
    resources[target]=dict(logic=logic,unit='estimated ALMs' if target=='cv' else 'synthesis LEs',
        registers=number('Total registers'),memory_bits=number('Total block memory bits' if target=='cv' else 'Total memory bits'),
        arithmetic_blocks=number('Total DSP Blocks' if target=='cv' else 'Embedded Multiplier 9-bit elements'),
        arithmetic_unit='DSP blocks' if target=='cv' else '9-bit multiplier elements',
        program_rom_included=False,fitted=False,timing_closed=False)
validation=dict(date='2026-10-17',tests=tests,synthesis=resources,
    limitations=['program ROM external and excluded from area','no physical board test',
                 'no comparison against silicon timing','no ADPCM/MIDI/ADC capture validation'])
(ROOT/'docs/mcu-validation.json').write_text(json.dumps(validation,indent=2)+'\n')
outputs=ROOT/'outputs'
report=outputs/'Alternativa-8051.md';assert report.exists()
paths=[ROOT/x for x in ('README.md','LICENSE','.gitignore')]
for folder in ('rtl','tests','tools','synth','docs','LICENSES'):
    paths += [x for x in (ROOT/folder).rglob('*') if x.is_file() and '__pycache__' not in x.parts]
archive=outputs/'snark-barker-fpga-8051.zip'
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
    for path in sorted(paths):
        assert path.suffix.lower() not in ('.hex','.bin','.mem','.exe','.wav','.sof','.rbf','.zip','.uc')
        z.write(path,path.relative_to(ROOT).as_posix())
    z.write(report,'MCU-REPORT.md')
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    assert not any(x.startswith(('reference/','work/','build/')) for x in z.namelist())
(outputs/'SHA256SUMS-8051.txt').write_text(f'{sha(archive)}  {archive.name}\n{sha(report)}  {report.name}\n')
print(json.dumps(resources,indent=2))
print('Packaged without firmware, external binaries, or bitstreams:',archive.name)
