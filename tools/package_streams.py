#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Collect verified stateful-stream evidence, retaining discrepancies explicitly."""
import argparse,hashlib,json,shutil,zipfile
from pathlib import Path
from qualify_fidelity import read_trace,dac,difference

ROOT=Path(__file__).resolve().parents[1]
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--results',type=Path,default=ROOT/'build/streams-final')
a=p.parse_args();folder=a.results.resolve();assert folder.is_relative_to(ROOT/'build')
result=json.loads((folder/'result.json').read_text())
assert result['harness_result']=='pass' and result['rtl_changed'] is False
assert {(r['profile'],r['clock_hz']) for r in result['runs']}=={
    (p,c) for p in ('creative','anchor') for c in (50000000,28125000)}
assert len(result['runs'])==4 and len(result['cross_clock'])==32
assert len(result['negative_controls'])==2 and all(n['result']=='rejected' for n in result['negative_controls'])
for rel,digest in result['source_hashes'].items():assert sha(ROOT/rel)==digest,rel
assert sha(folder/'cases.json')==result['stimulus_sha256']
evidence=ROOT/'docs/streams-evidence';evidence.mkdir(exist_ok=True)
files=[(folder/'cases.json',evidence/'cases.json'),
       (folder/'negative-controls.json',evidence/'negative-controls.json'),
       (folder/'negative-warm-clear/simulation.log',evidence/'negative-warm-clear.log')]
traces={}
for run in result['runs']:
    name=f"{run['profile']}-{run['clock_hz']}"
    assert run['harness_result']=='pass' and len(run['adpcm'])==3
    assert sha(folder/name/'trace.csv')==run['trace_sha256']
    assert 'cases=16' in (folder/name/'simulation.log').read_text()
    rows=read_trace(folder/name/'trace.csv');traces[run['profile'],run['clock_hz']]=rows
    # Recompute all arrangement observations from the release trace. Unequal
    # sequences must remain unequal in the report, never turned into passes.
    for mode,fmt in enumerate(run['adpcm']):
        reference=dac(rows,mode*10)
        for variant,observation in enumerate(fmt['arrangements'],1):
            observed=dac(rows,mode*10+variant)
            assert observation['sample_count']==len(observed)
            assert observation['compared_to_continuous']==difference(reference,observed)
    for file in ('trace.csv','simulation.log','result.json'):
        files.append((folder/name/file,evidence/(name+'-'+file)))
for clock in result['cross_firmware']:
    for case in clock['cases']:
        assert case['comparison']==difference(dac(traces['creative',clock['clock_hz']],case['case']),
            dac(traces['anchor',clock['clock_hz']],case['case']))
for case in result['cross_clock']:
    observed=difference(dac(traces[case['profile'],50000000],case['case']),
        dac(traces[case['profile'],case['clock_hz']],case['case']))
    assert case['comparison']==observed and observed['equal']
for target in ('cv','civ'):
    manifest=json.loads((ROOT/f'docs/profiles-evidence/{target}.sources.json').read_text())
    assert manifest['top']=='sb_profiles' and manifest['firmware_used'] is False
    for rel,digest in manifest['sources'].items():assert sha(ROOT/rel)==digest,rel
inventory=json.loads((ROOT/'docs/reference-inventory.json').read_text())
for item in inventory['files']:
    assert sha(ROOT/'reference/snark-barker'/item['path'])==item['sha256'],item['path']
for source,destination in files:shutil.copy2(source,destination)
result['evidence_hashes']={dest.name:sha(dest) for _,dest in files}
result['source_and_reference_integrity_verified']=True
result['unchanged_synthesis_sources_verified']=True
(ROOT/'docs/streams-validation.json').write_text(json.dumps(result,indent=2)+'\n')
outputs=ROOT/'outputs';report=outputs/'Bloques-y-High-Speed.md';assert report.exists()
paths=[ROOT/x for x in ('README.md','LICENSE','.gitignore')]
for name in ('rtl','tests','tools','synth','docs','LICENSES','config'):
    paths += [x for x in (ROOT/name).rglob('*') if x.is_file() and '__pycache__' not in x.parts]
archive=outputs/'snark-barker-fpga-bloques.zip'
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
    for path in sorted(paths):
        assert path.suffix.lower() not in ('.hex','.bin','.mem','.exe','.wav','.voc','.s16','.sof','.rbf','.zip','.uc')
        z.write(path,path.relative_to(ROOT).as_posix())
    z.write(report,'STREAMS-REPORT.md')
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    assert not any(x.startswith(('reference/','work/','build/')) for x in z.namelist())
(outputs/'SHA256SUMS-bloques.txt').write_text(f'{sha(archive)}  {archive.name}\n{sha(report)}  {report.name}\n')
print('Verified traces, preserved differences, source/reference hashes and exclusions:',archive.name)
