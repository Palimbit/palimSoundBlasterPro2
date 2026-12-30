#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Inventory the original clone without executing or extracting its assets."""
from pathlib import Path
import hashlib
import json
import subprocess
import zipfile

ROOT=Path(__file__).resolve().parents[1]
REF=ROOT/'reference/snark-barker'
def git(*args):
    return subprocess.check_output(['git','-c',f'safe.directory={REF.as_posix()}',
        '-C',str(REF),*args],text=True).strip()
commit=git('rev-parse','HEAD')
assert commit=='56ed836bd18a120ae084216a1a2f9f8f1fc77076', 'Unexpected upstream revision; review changes first'
entries=[]
for rel in git('ls-files').splitlines():
    f=REF/rel
    data=f.read_bytes()
    notice='Root README asserts CC-BY-SA-4.0; no independent file notice verified'
    policy='Reference only; do not include in HDL/source package'
    if rel in ('README.md','sbdiag/README.md','sbdiag/SBDIAG.CPP'):
        notice='Explicit CC-BY-SA-4.0 notice in this file'
    if rel=='firmware/sb.hex':
        notice='No embedded license/author notice; root license insufficient to establish firmware rights'
        policy='Unchanged clone; isolated local MCU simulation authorized by subsequent user fidelity request; never package/publish firmware'
    elif rel=='sbdiag/TADA.WAV':
        notice='No asset-specific license/provenance established'
    elif rel=='sbdiag/SBDIAG.EXE':
        notice='Sibling source has CC-BY-SA-4.0; binary correspondence/dependencies not verified'
        policy='Never executed; excluded from package'
    item=dict(path=rel,bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),
              license_evidence=notice,reuse_policy=policy)
    if f.suffix.lower()=='.zip':
        with zipfile.ZipFile(f) as z:
            item['archive_members']=[dict(path=x.filename,bytes=x.file_size,
                sha256=hashlib.sha256(z.read(x)).hexdigest(),
                license_evidence='No member-specific notice established; reference only')
                for x in z.infolist()]
    entries.append(item)
# Validate Intel HEX record structure/checksums only, without outputting code.
memory={};eof=False
for line in (REF/'firmware/sb.hex').read_text().splitlines():
    assert line.startswith(':')
    record=bytes.fromhex(line[1:])
    assert len(record)==record[0]+5 and sum(record)%256==0
    count,addr,kind=record[0],int.from_bytes(record[1:3],'big'),record[3]
    assert kind in (0,1), 'Unexpected HEX address extension; inspect manually'
    if kind==0:
        for offset,value in enumerate(record[4:4+count]):
            assert addr+offset not in memory
            memory[addr+offset]=value
    else:eof=True
assert eof
out=ROOT/'docs/reference-inventory.json'
out.write_text(json.dumps(dict(url='https://github.com/schlae/snark-barker',
    commit=commit,unchanged=not git('status','--porcelain'),
    hex_structure=dict(checksums_valid=True,populated_bytes=len(memory),
      lowest_address=min(memory),highest_address=max(memory),executed_as_host_program=False,
      isolated_mcu_evaluation_recorded_separately=True),
    files=entries),indent=2)+'\n')
print(f'Audited {len(entries)} files; HEX structure valid; no reference program executed on host')
