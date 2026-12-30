#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify and collect complete length/rate qualification, excluding private ROM."""
import argparse,json,shutil,zipfile
from pathlib import Path
from qualify_limits import ROOT,sha,analyze,make_cases

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--results',type=Path,default=ROOT/'build/limits-final')
a=p.parse_args();folder=a.results.resolve();assert folder.is_relative_to(ROOT/'build')
result=json.loads((folder/'result.json').read_text())
assert result['result']=='pass' and result['quick'] is False and result['rtl_changed'] is False
assert len(result['runs'])==4 and len(result['cross_clock'])==52
assert {(r['profile'],r['clock_hz']) for r in result['runs']}=={
    (profile,clock) for profile in ('creative','anchor') for clock in (50000000,28125000)}
assert len(result['negative_controls'])==2 and all(n['result']=='rejected' for n in result['negative_controls'])
for rel,digest in result['source_hashes'].items():assert sha(ROOT/rel)==digest,rel
cases=json.loads((folder/'cases.json').read_text());assert cases==make_cases() and len(cases)==26
assert sha(folder/'cases.json')==result['stimulus_sha256']
evidence=ROOT/'docs/limits-evidence';evidence.mkdir(exist_ok=True)
files=[(folder/'cases.json',evidence/'cases.json')]
for run in result['runs']:
    name=f"{run['profile']}-{run['clock_hz']}";trace=folder/name/'trace.csv'
    assert run['result']=='pass' and sha(trace)==run['trace_sha256']
    assert run['cases']==analyze(trace,cases)
    assert 'cases=26' in (folder/name/'simulation.log').read_text()
    for file in ('trace.csv','simulation.log','result.json'):
        files.append((folder/name/file,evidence/(name+'-'+file)))
for name in ('negative-length','negative-irq-race'):
    files.append((folder/name/'simulation.log',evidence/(name+'.log')))
indexed={(r['profile'],r['clock_hz'],c['id']):c for r in result['runs'] for c in r['cases']}
for comparison in result['cross_clock']:
    left=indexed[comparison['profile'],50000000,comparison['case']]
    right=indexed[comparison['profile'],comparison['clock_hz'],comparison['case']]
    assert comparison['equal'] and left['dac_sha256']==right['dac_sha256']
result['cross_firmware']=[dict(clock_hz=clock,case=c['id'],same_samples=
    indexed['creative',clock,c['id']]['dac_sha256']==indexed['anchor',clock,c['id']]['dac_sha256'])
    for clock in (50000000,28125000) for c in cases]
# Preserve the existing area claims only if every measured production source matches.
for target in ('cv','civ'):
    manifest=json.loads((ROOT/f'docs/profiles-evidence/{target}.sources.json').read_text())
    assert manifest['top']=='sb_profiles' and manifest['firmware_used'] is False
    for rel,digest in manifest['sources'].items():assert sha(ROOT/rel)==digest,rel
inventory=json.loads((ROOT/'docs/reference-inventory.json').read_text())
for item in inventory['files']:
    assert sha(ROOT/'reference/snark-barker'/item['path'])==item['sha256'],item['path']
for source,destination in files:shutil.copy2(source,destination)
result['evidence_hashes']={dest.name:sha(dest) for _,dest in files}
result['reference_integrity_and_unchanged_synthesis_sources_verified']=True
(ROOT/'docs/limits-validation.json').write_text(json.dumps(result,indent=2)+'\n')
outputs=ROOT/'outputs';report=outputs/'Limites-DMA-y-Velocidades.md';assert report.exists()
paths=[ROOT/x for x in ('README.md','LICENSE','.gitignore')]
for name in ('rtl','tests','tools','synth','docs','LICENSES','config'):
    paths += [x for x in (ROOT/name).rglob('*') if x.is_file() and '__pycache__' not in x.parts]
archive=outputs/'snark-barker-fpga-limites.zip'
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
    for path in sorted(paths):
        assert path.suffix.lower() not in ('.hex','.bin','.mem','.exe','.wav','.voc','.s16','.sof','.rbf','.zip','.uc')
        z.write(path,path.relative_to(ROOT).as_posix())
    z.write(report,'LIMITS-REPORT.md')
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    assert not any(x.startswith(('reference/','work/','build/')) for x in z.namelist())
(outputs/'SHA256SUMS-limites.txt').write_text(f'{sha(archive)}  {archive.name}\n{sha(report)}  {report.name}\n')
print('Full length/rate evidence, source hashes, reference and exclusions verified:',archive.name)
