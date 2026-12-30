#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Package independent-model evidence and authored source, never firmware."""
import argparse,json,shutil,zipfile
from pathlib import Path
from investigate_adpcm import ROOT,REF,PIN,sha,rows,samples,IDS
from qualify_fidelity import difference

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--results',type=Path,default=ROOT/'build/independent-verified')
a=p.parse_args();folder=a.results.resolve();assert folder.is_relative_to(ROOT/'build')
result=json.loads((folder/'result.json').read_text())
assert result['result']=='completed' and result['rtl_changed'] is False
assert result['independent_core']['commit']==PIN and result['independent_core']['modified'] is False
for rel,digest in result['source_hashes'].items():assert sha(ROOT/rel)==digest,rel
assert len(result['runs'])==2 and len(result['causal_probes'])==3
evidence=ROOT/'docs/independent-evidence';evidence.mkdir(exist_ok=True)
files=[];originals={}
for run in result['runs']:
    label=run['profile'];trace=rows(folder/label/'trace.csv');originals[label]=trace
    assert run['all_samples_match'] and len(run['comparisons'])==24
    assert sha(folder/label/'trace.csv')==run['trace_sha256']
    for c in run['comparisons']:
        baseline=rows(ROOT/f"docs/streams-evidence/{label}-{c['clock_hz']}-trace.csv")
        assert c['comparison']==difference(samples(trace,c['case']),samples(baseline,c['case']))
        assert c['comparison']['equal']
    for name in ('trace.csv','simulation.log','result.json'):
        files.append((folder/label/name,evidence/(label+'-'+name)))
for probe in result['causal_probes']:
    label=probe['name'];trace=rows(folder/label/'trace.csv');profile=probe['original_profile']
    assert sha(folder/label/'trace.csv')==probe['trace_sha256']
    assert probe['changed_bytes']==1 and probe['target_comparison']['equal']
    target=originals['anchor'] if probe['experimental_count']==2 else originals[profile]
    target_case=1 if probe['experimental_count']==2 else 0
    assert difference(samples(trace,1),samples(target,target_case))['equal']
    assert not difference(samples(trace,1),samples(originals[profile],1))['equal']
    for case in IDS:
        if case!=1:assert difference(samples(trace,case),samples(originals[profile],case))['equal']
    for name in ('trace.csv','simulation.log','result.json'):
        files.append((folder/label/name,evidence/(label+'-'+name)))
for target in ('cv','civ'):
    manifest=json.loads((ROOT/f'docs/profiles-evidence/{target}.sources.json').read_text())
    assert manifest['top']=='sb_profiles' and manifest['firmware_used'] is False
    for rel,digest in manifest['sources'].items():assert sha(ROOT/rel)==digest,rel
inventory=json.loads((ROOT/'docs/reference-inventory.json').read_text())
for item in inventory['files']:
    assert sha(ROOT/'reference/snark-barker'/item['path'])==item['sha256'],item['path']
for source,destination in files:shutil.copy2(source,destination)
result['evidence_hashes']={dest.name:sha(dest) for _,dest in files}
result['original_reference_and_synthesis_sources_verified']=True
(ROOT/'docs/independent-validation.json').write_text(json.dumps(result,indent=2)+'\n')
dependency=dict(url='https://github.com/jarikomppa/emu8051',commit=PIN,reviewed='2026-10-18',
    use='external simulation dependency; no production HDL, no UI, no third-party files in release',
    license='MIT, individually verified in each compiled source/header',
    source_files={name:sha(REF/name) for name in ('core.c','opcodes.c','disasm.c','emu8051.h','LICENSE')},
    unchanged=True,pin_cycle_exact=False,firmware_rights_granted=False)
(ROOT/'docs/independent-dependency.json').write_text(json.dumps(dependency,indent=2)+'\n')
outputs=ROOT/'outputs';report=outputs/'Causa-ADPCM.md';assert report.exists()
paths=[ROOT/x for x in ('README.md','LICENSE','.gitignore')]
for name in ('rtl','tests','tools','synth','docs','LICENSES','config'):
    paths += [x for x in (ROOT/name).rglob('*') if x.is_file() and '__pycache__' not in x.parts]
archive=outputs/'snark-barker-fpga-investigacion-adpcm.zip'
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
    for path in sorted(paths):
        assert path.suffix.lower() not in ('.hex','.bin','.mem','.exe','.wav','.voc','.s16','.sof','.rbf','.zip','.uc')
        z.write(path,path.relative_to(ROOT).as_posix())
    z.write(report,'ADPCM-CAUSE-REPORT.md')
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    assert not any(x.startswith(('reference/','work/','build/')) for x in z.namelist())
(outputs/'SHA256SUMS-investigacion-adpcm.txt').write_text(
    f'{sha(archive)}  {archive.name}\n{sha(report)}  {report.name}\n')
print('Independent comparisons, causal probes, originals and release exclusions verified:',archive.name)
