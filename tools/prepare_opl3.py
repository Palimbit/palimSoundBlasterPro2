#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Prepare the adapted OPL3 synthesizer from the pinned public upstream.

Reads gtaylormb/opl3_fpga from a local clone in reference/opl3_fpga (never
modified), takes each file from the pinned Git commit, normalizes it to LF,
applies patches/opl3_fpga/*.patch and writes the result to build/opl3-deps/opl3.
Every input and output is checked against config/opl3-dependency.json, so the
prepared stage is reproducible byte for byte.

One-time setup of the reference clone (any location works with --reference):

    git clone https://github.com/gtaylormb/opl3_fpga.git reference/opl3_fpga

The upstream HDL and the patch are LGPL-3.0-or-later; nothing generated here is
committed.
"""
import argparse
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / 'config/opl3-dependency.json'
DEFAULT_OUTPUT = ROOT / 'build/opl3-deps'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(ok, message):
    if not ok:
        raise SystemExit('prepare_opl3: ' + message)


def git(reference, *args):
    return subprocess.check_output(
        ['git', '-c', f'safe.directory={reference.as_posix()}', '-c', 'core.autocrlf=false',
         '-C', str(reference), *args])


def verify_stage(stage, spec):
    """Return {staged name: sha256} after checking every prepared file."""
    found = {}
    for entry in spec['files']:
        path = stage / entry['staged']
        require(path.is_file(), f'missing {entry["staged"]}')
        digest = sha(path.read_bytes())
        require(digest == entry['staged_sha256'], f'{entry["staged"]}: unexpected content')
        found[entry['staged']] = digest
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--reference', type=Path, default=ROOT / 'reference/opl3_fpga',
                        help='local clone of gtaylormb/opl3_fpga (read only)')
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    spec = json.loads(MANIFEST.read_text(encoding='utf-8'))
    out = args.output.resolve()
    require(out.is_relative_to(ROOT / 'build'), 'output must be under build/')
    if out.exists():
        verify_stage(out, spec)
        print('OPL3 stage already prepared and verified:', out.relative_to(ROOT).as_posix())
        return

    reference = args.reference.resolve()
    require((reference / '.git').exists(), f'no Git clone at {reference}; see --help')
    commit = spec['commit']
    git(reference, 'cat-file', '-e', commit + '^{commit}')

    patch = ROOT / spec['preparation']['patch']
    require(sha(patch.read_bytes()) == spec['preparation']['patch_sha256'], 'patch differs from manifest')

    temp = out.with_name(out.name + '.partial')
    if temp.exists():
        shutil.rmtree(temp)
    (temp / 'opl3').mkdir(parents=True)
    for entry in spec['files']:
        # Read the committed blob, independent of the clone's checkout settings.
        data = git(reference, 'show', f'{commit}:{entry["upstream"]}').replace(b'\r\n', b'\n')
        require(sha(data) == entry['upstream_lf_sha256'], f'{entry["upstream"]}: upstream differs')
        require(b'GNU Lesser General Public License' in data, f'{entry["upstream"]}: LGPL notice')
        (temp / entry['staged']).write_bytes(data)
    license_text = git(reference, 'show', f'{commit}:COPYING.LESSER').replace(b'\r\n', b'\n')
    (temp / 'opl3/COPYING.LESSER').write_bytes(license_text)

    # Inside this repository git apply resolves paths from the top level and
    # would silently skip files elsewhere, so name the directory explicitly.
    subprocess.run(['git', '-c', 'core.autocrlf=false', 'apply', '-p1',
                    '--directory=' + temp.relative_to(ROOT).as_posix(), str(patch)],
                   cwd=ROOT, check=True)
    staged = verify_stage(temp, spec)
    result = dict(upstream=spec['upstream'], commit=commit,
                  patch=spec['preparation']['patch'], patch_sha256=spec['preparation']['patch_sha256'],
                  staged=staged, license=spec['license'])
    (temp / 'manifest.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    temp.rename(out)
    print(f'Prepared {len(staged)} adapted OPL3 files from {commit[:12]} in',
          out.relative_to(ROOT).as_posix())


if __name__ == '__main__':
    main()
