#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify and collect ADPCM evidence without ROMs, binaries, or third-party code."""
import argparse, hashlib, json, shutil, zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--results',type=Path,default=ROOT/'build/fidelity-final')
a=p.parse_args();folder=a.results.resolve()
assert folder.is_relative_to(ROOT/'build')
result=json.loads((folder/'result.json').read_text())
assert result['harness_result']=='pass' and len(result['runs'])==4
assert len(result['cross_clock'])==20 and len(result['negative_controls'])==2
for rel,digest in result['source_hashes'].items():assert sha(ROOT/rel)==digest,rel
for run in result['runs']:
    assert run['harness']=='pass' and run['hand_arithmetic']=='pass' and len(run['adpcm'])==10
    assert sha(folder/f"{run['profile']}-{run['clock_hz']}"/'trace.csv')==run['trace_sha256']
assert all(c['comparison']['equal'] for c in result['cross_clock'])
assert all(c['comparison']['equal'] for clock in result['cross_firmware'] for c in clock['cases'])
# New work changes tests/tools/docs only. Retain current synthesis claims only
# after proving the measured production RTL still matches the source manifests.
for target in ('cv','civ'):
    manifest=json.loads((ROOT/f'docs/profiles-evidence/{target}.sources.json').read_text())
    assert manifest['top']=='sb_profiles' and manifest['firmware_used'] is False
    for rel,digest in manifest['sources'].items():assert sha(ROOT/rel)==digest,rel
inventory=json.loads((ROOT/'docs/reference-inventory.json').read_text())
for item in inventory['files']:
    assert sha(ROOT/'reference/snark-barker'/item['path'])==item['sha256'],item['path']
evidence=ROOT/'docs/fidelity-evidence';evidence.mkdir(exist_ok=True)
shutil.copy2(folder/'cases.json',evidence/'cases.json')
for run in result['runs']:
    name=f"{run['profile']}-{run['clock_hz']}"
    for file in ('trace.csv','simulation.log','result.json'):
        shutil.copy2(folder/name/file,evidence/(name+'-'+file))
for file in ('simulation.log','rejection.json'):
    shutil.copy2(folder/'negative-nibble-order'/file,evidence/('negative-'+file))
result['evidence_hashes']={x.name:sha(x) for x in evidence.iterdir() if x.is_file()}
result['reference_inventory_verified']=True
result['previous_synthesis_sources_verified']=True
(ROOT/'docs/fidelity-validation.json').write_text(json.dumps(result,indent=2)+'\n')
outputs=ROOT/'outputs';report=outputs/'Fidelidad-ADPCM.md';assert report.exists()
paths=[ROOT/x for x in ('README.md','LICENSE','.gitignore')]
for name in ('rtl','tests','tools','synth','docs','LICENSES','config'):
    paths += [x for x in (ROOT/name).rglob('*') if x.is_file() and '__pycache__' not in x.parts]
archive=outputs/'snark-barker-fpga-fidelidad.zip'
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
    for path in sorted(paths):
        assert path.suffix.lower() not in ('.hex','.bin','.mem','.exe','.wav','.voc','.s16','.sof','.rbf','.zip','.uc')
        z.write(path,path.relative_to(ROOT).as_posix())
    z.write(report,'FIDELITY-REPORT.md')
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    assert not any(x.startswith(('reference/','work/','build/')) for x in z.namelist())
(outputs/'SHA256SUMS-fidelidad.txt').write_text(
    f'{sha(archive)}  {archive.name}\n{sha(report)}  {report.name}\n')
print('Verified source/reference hashes, existing synthesis, traces and exclusions:',archive.name)
