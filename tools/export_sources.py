#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Export checked HDL inputs for a host project; no firmware or BIOS required."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(path, digest):
    if not path.is_file() or sha(path) != digest:
        raise ValueError('Dependency identity mismatch: '+str(path))


def quote(path):
    text = Path(path).as_posix()
    if any(c in text for c in '{}\r\n'):
        raise ValueError('Unsupported Tcl path character: '+text)
    return '{'+text+'}'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', choices=['card','mister-pcs86'], default='card')
    parser.add_argument('--jtcores', type=Path, required=True)
    parser.add_argument('--microcode', type=Path, required=True, help='Output of prepare_mcu.py')
    parser.add_argument('--saa1099', type=Path, help='Directory with pinned saa1099.sv and LICENSE')
    parser.add_argument('--output', type=Path, required=True, help='Fresh generated directory in host build tree')
    args = parser.parse_args()
    out, jt, micro = (p.resolve() for p in (args.output, args.jtcores, args.microcode))
    if out.exists():
        parser.error('output must be a fresh directory')
    manifest = json.loads((ROOT/'config/hdl-sources.json').read_text())
    pin = json.loads((ROOT/'config/jt8051-dependency.json').read_text())
    head = subprocess.check_output(['git','-c','safe.directory='+jt.as_posix(),
                                    '-C',str(jt),'rev-parse','HEAD'], text=True).strip()
    if head != pin['commit']:
        raise ValueError('JT8051 revision mismatch')
    for name, digest in pin['sources'].items():
        verify(jt/name, digest)
    for name, digest in pin['generated'].items():
        verify(micro/name, digest)
    sources = [jt/name for name in pin['sources'] if name.endswith('.v') and '/hdl/' in name]
    names = list(manifest['generic'])
    if args.profile == 'mister-pcs86':
        if args.saa1099 is None:
            parser.error('--saa1099 is required for the MiSTer composition')
        cms = args.saa1099.resolve()
        cms_pin = json.loads((ROOT/'docs/cms-dependency.json').read_text())
        for name, digest in cms_pin['files'].items():
            verify(cms/name, digest)
        sources += [cms/'saa1099.sv']
        names += manifest['mister_pcs86_additions']
    for name in names:
        path = ROOT/name
        if not path.resolve().is_relative_to(ROOT) or not path.is_file():
            raise ValueError('Invalid owned source path: '+name)
        sources.append(path)
    includes = [ROOT/name for name in manifest['include_directories']] + [out]
    # Verify every Tcl path before making output. No global environment mutation.
    for path in sources + includes:
        quote(path)
    out.mkdir(parents=True)
    for name in pin['generated']:
        shutil.copy2(micro/name, out/name)
    qip = ['# SPDX-License-Identifier: GPL-3.0-or-later', '# Generated for this checkout; regenerate after moving it.']
    qip += ['set_global_assignment -name SEARCH_PATH '+quote(p) for p in includes]
    for path in sources:
        qip.append('set_global_assignment -name '+('VERILOG_FILE' if path.suffix=='.v' else 'SYSTEMVERILOG_FILE')+' '+quote(path))
    if args.profile == 'mister-pcs86':
        qip.append('set_global_assignment -name SDC_FILE '+quote(ROOT/manifest['mister_constraints']))
    (out/'soundblaster.qip').write_text('\n'.join(qip)+'\n')
    result = dict(schema='soundblaster-export-v1', profile=args.profile,
                  root=str(ROOT), include_directories=[str(p) for p in includes],
                  sources=[str(p) for p in sources], source_hashes={str(p):sha(p) for p in sources},
                  jt8051_commit=pin['commit'], generated_microcode=pin['generated'],
                  firmware_included=False, bios_included=False,
                  host_owned_modules=manifest['host_owned_modules'] if args.profile=='mister-pcs86' else [])
    (out/'sources.json').write_text(json.dumps(result,indent=2)+'\n')
    print('Exported',args.profile,len(sources),'checked sources to',out)


if __name__ == '__main__':
    main()
