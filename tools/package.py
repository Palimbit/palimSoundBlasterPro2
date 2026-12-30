#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Record matching-source evidence and package only authored project files."""
from pathlib import Path
import argparse
import hashlib
import json
import re
import shutil
import zipfile

ROOT=Path(__file__).resolve().parents[1]
if (ROOT/'rtl/mcu/sb_mcu.sv').exists():
    raise SystemExit('The project now includes a GPL MCU alternative; use tools/package_mcu.py. The original stage-1 ZIP is preserved in outputs/.')
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--sim',type=Path,default=ROOT/'build/sim-final')
p.add_argument('--cv',type=Path,default=ROOT/'build/area-qualified/cv')
p.add_argument('--civ',type=Path,default=ROOT/'build/area-qualified/civ')
a=p.parse_args()
digest=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
result=json.loads((a.sim/'result.json').read_text())
assert result['result']=='pass'
for rel,expected in result['sources'].items():
    assert digest(ROOT/rel)==expected, f'Source changed after simulation: {rel}'
evidence=ROOT/'docs/evidence'
evidence.mkdir(exist_ok=True)
for test in result['tests']:
    shutil.copy2(a.sim/test['name']/'simulation.log', evidence/f"{test['name']}.log")
resources={}
for target,folder in [('cv',a.cv),('civ',a.civ)]:
    manifest=json.loads((folder/'source_manifest.json').read_text())
    for rel,expected in manifest['sources'].items():
        assert digest(ROOT/rel)==expected,f'Source changed after synthesis: {rel}'
    shutil.copy2(folder/'source_manifest.json',evidence/f'{target}.sources.json')
    summary=(folder/'reports/sb_area.map.summary').read_text()
    report=(folder/'reports/sb_area.map.rpt').read_text()
    assert 'Status : Successful' in summary
    for extension in ('summary','rpt'):
        shutil.copy2(folder/f'reports/sb_area.map.{extension}',evidence/f'{target}.map.{extension}')
    number=lambda pattern:int(re.search(pattern,report).group(1).replace(',',''))
    summary_number=lambda label:int(re.search(re.escape(label)+r'\s*:\s*([\d,]+)',summary).group(1).replace(',',''))
    resources[target]=dict(
        device='5CSEBA6U23I7' if target=='cv' else 'EP4CE55F23C8',
        logic=number(r'Estimate of Logic utilization \(ALMs needed\)\s*;\s*([\d,]+)') if target=='cv'
              else int(re.search(r'Total logic elements\s*:\s*([\d,]+)',summary).group(1).replace(',','')),
        logic_unit='estimated ALMs' if target=='cv' else 'synthesis LEs',
        registers=number(r'Total registers\s*;\s*([\d,]+)'),
        memory_bits=summary_number('Total block memory bits' if target=='cv' else 'Total memory bits'),
        dsp_or_multiplier_blocks=summary_number('Total DSP Blocks' if target=='cv' else 'Embedded Multiplier 9-bit elements'),
        fitted=False,timing_closed=False)
validation=dict(date='2026-10-17',simulation=result,synthesis=resources,
    source_hashes={x.relative_to(ROOT).as_posix():digest(x) for x in
                   sorted((ROOT/'rtl').glob('*.sv'))+[ROOT/'synth/area.tcl']},
    limitations=['isolated synthesis only','no Fmax or timing closure',
                 'no physical test','no fpgaMach integration','no full DSP compatibility'])
(ROOT/'docs/validation.json').write_text(json.dumps(validation,indent=2)+'\n')
outputs=ROOT/'outputs'; outputs.mkdir(exist_ok=True)
report=outputs/'Informe.md'
assert report.exists(), 'Write the handoff report first'
paths=[ROOT/x for x in ['README.md','LICENSE','.gitignore']]
for folder in ('rtl','tests','tools','synth','docs'):
    paths += [x for x in (ROOT/folder).rglob('*') if x.is_file() and '__pycache__' not in x.parts]
paths=sorted(paths)
archive=outputs/'snark-barker-fpga-etapa1.zip'
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
    for path in paths:
        assert path.suffix.lower() not in ('.hex','.exe','.wav','.rbf','.sof','.bin','.zip')
        z.write(path,path.relative_to(ROOT).as_posix())
    z.write(report,'REPORT.md')
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    assert not any(x.startswith(('reference/','build/','work/')) for x in z.namelist())
(outputs/'SHA256SUMS.txt').write_text(f'{digest(archive)}  {archive.name}\n{digest(report)}  {report.name}\n')
print(json.dumps(resources,indent=2))
print(f'Packaged {len(paths)+1} authored/evidence files: {archive.name}')
