#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only review of Git candidates or exact staged blobs; stdlib only."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
LOCAL_ROOTS = {'reference', 'work', 'build', 'outputs'}
FORBIDDEN = {
    '.hex', '.bin', '.mem', '.uc', '.exe', '.com', '.dll', '.sof', '.rbf', '.pof',
    '.jic', '.vvp', '.zip', '.7z', '.lib', '.raw', '.wav', '.vcd', '.fst',
    '.rom', '.img', '.dsk', '.vhd', '.iso',
}
CODE_SUFFIXES = {'.py', '.sv', '.svh', '.v', '.c', '.cpp', '.h', '.tcl', '.mk', '.asm'}
LINK = re.compile(r'\]\(\s*(<[^>]+>|[^\s)]+)(?:\s+"[^"\n]*")?\s*\)')
PRIVATE_KEY = re.compile(rb'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----')
# Absolute paths inside a user's home directory reveal local accounts and layouts;
# record portable labels instead (see tools/local_paths.py).
HOME_PATH = re.compile(
    rb'(?i)(?:\b[a-z]:[\\/]+users[\\/]+[^\\/"\s]+'
    rb'|(?<![\w.])/(?:home|users)/[^/"\s]+/)')


def git(*args, cwd=ROOT, data=None):
    return subprocess.check_output(
        ['git', '-c', f'safe.directory={cwd.as_posix()}',
         '-c', 'core.excludesFile=', '-C', str(cwd), *args], input=data)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def local_only(name):
    path = PurePosixPath(name)
    return (bool(path.parts) and path.parts[0] in LOCAL_ROOTS) or (
        len(path.parts) > 1 and path.parts[0] == 'docs'
        and (path.parts[1] == 'evidence' or path.parts[1].endswith('-evidence')))


def staged_files(errors):
    entries = {}
    for row in git('ls-files', '--stage', '-z').split(b'\0'):
        if not row:
            continue
        meta, raw_name = row.split(b'\t', 1)
        mode, oid, stage = meta.decode('ascii').split()
        name = raw_name.decode('utf-8')
        if stage != '0' or mode not in {'100644', '100755'}:
            errors.append(f'{name}: unresolved entry, symlink or submodule')
            continue
        entries[name] = oid
    # One batch reads the index objects, independent of subsequent worktree edits.
    blobs = git('cat-file', '--batch', data=(
        '\n'.join(entries.values()) + ('\n' if entries else '')).encode('ascii'))
    offset = 0
    files = {}
    for name in entries:
        end = blobs.index(b'\n', offset)
        _, kind, size = blobs[offset:end].split()
        if kind != b'blob':
            raise RuntimeError(f'{name}: expected a blob')
        start = end + 1
        offset = start + int(size)
        files[name] = blobs[start:offset]
        if blobs[offset:offset + 1] != b'\n':
            raise RuntimeError('Invalid git cat-file framing')
        offset += 1
    return files


def candidate_files(errors):
    names = sorted(set(x.decode('utf-8') for x in git(
        'ls-files', '--cached', '--others', '--exclude-standard', '-z').split(b'\0') if x))
    files = {}
    for name in names:
        path = ROOT / name
        if path.is_symlink() or not path.resolve().is_relative_to(ROOT):
            errors.append(f'{name}: link or path outside repository')
        elif not path.is_file():
            errors.append(f'{name}: missing or nonregular file')
        else:
            files[name] = path.read_bytes()
    return files


def reference_check(files, errors):
    ref = ROOT / 'reference/snark-barker'
    if not ref.exists():
        return {'result': 'absent; not required for documentation/basic test'}
    inventory = json.loads(files['docs/reference-inventory.json'])
    actual = git('rev-parse', 'HEAD', cwd=ref).decode().strip()
    if actual != inventory['commit']:
        errors.append('reference/snark-barker: commit differs from inventory')
    recorded = {entry['path']: entry for entry in inventory['files']}
    tracked = {x.decode('utf-8') for x in git('ls-files', '-z', cwd=ref).split(b'\0') if x}
    if tracked != set(recorded):
        errors.append('reference/snark-barker: tracked file inventory differs')
    for name, entry in recorded.items():
        path = ref / name
        if not path.is_file() or sha(path.read_bytes()) != entry['sha256']:
            errors.append(f'reference/snark-barker/{name}: bytes differ from inventory')
    return {'commit': actual, 'files_checked': len(recorded)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--staged', action='store_true', help='read exact index objects')
    parser.add_argument('--json', action='store_true', help='emit a JSON report to stdout')
    args = parser.parse_args()
    top = Path(git('rev-parse', '--show-toplevel').decode().strip()).resolve()
    if top != ROOT:
        raise RuntimeError('Expected a standalone Git repository at project root')
    errors = []
    files = staged_files(errors) if args.staged else candidate_files(errors)
    if not files:
        errors.append('No files to review')
    licenses = Counter()
    # Bundled external HDL keeps its upstream notices; it is accepted only
    # byte-identical to its dependency record.
    external = {}
    record = files.get('config/jtopl2-dependency.json')
    if record is not None:
        external = json.loads(record)['files']
    generated_links = []
    links_checked = 0
    for name, content in sorted(files.items()):
        path = PurePosixPath(name)
        if local_only(name) or path.suffix.lower() in FORBIDDEN:
            errors.append(f'{name}: local-only material in Git selection')
        if len(content) > 10 * 1024 * 1024:
            errors.append(f'{name}: exceeds 10 MiB; review before versioning')
        if PRIVATE_KEY.search(content):
            errors.append(f'{name}: private-key header detected')
        if HOME_PATH.search(content):
            errors.append(f'{name}: absolute path inside a user home directory')
        if name in external:
            if sha(content) != external[name]:
                errors.append(f'{name}: differs from its dependency record')
            elif path.suffix in CODE_SUFFIXES:
                licenses['external GPL-3.0-or-later'] += 1
        elif path.suffix in CODE_SUFFIXES and path.parts[0] in {'rtl', 'tests', 'tools', 'synth'}:
            match = re.search(rb'SPDX-License-Identifier:\s*([^\r\n]+)', content[:1024])
            license_id = match.group(1).decode().strip() if match else 'MISSING'
            licenses[license_id] += 1
            if license_id not in {'MIT', 'GPL-3.0-or-later'}:
                errors.append(f'{name}: missing or unexpected SPDX identifier')
        if path.suffix == '.json':
            try:
                json.loads(content)
            except (ValueError, UnicodeError) as exc:
                errors.append(f'{name}: invalid JSON ({exc})')
        if path.suffix != '.md':
            continue
        text = content.decode('utf-8-sig')
        text = re.sub(r'^\s*```[^\n]*\n.*?^\s*```\s*$', '', text,
                      flags=re.MULTILINE | re.DOTALL)
        for raw in LINK.findall(text):
            target = raw[1:-1] if raw.startswith('<') else raw
            url = urlsplit(target)
            if url.scheme or url.netloc or not url.path:
                continue
            resolved = (ROOT / path.parent / unquote(url.path)).resolve()
            if not resolved.is_relative_to(ROOT):
                errors.append(f'{name}: local link leaves repository: {target}')
                continue
            destination = resolved.relative_to(ROOT).as_posix()
            if local_only(destination):
                generated_links.append({'document': name, 'target': target})
            elif destination not in files and not any(
                    item.startswith(destination.rstrip('/') + '/') for item in files):
                errors.append(f'{name}: link target absent from selection: {target}')
            else:
                links_checked += 1
    reference = reference_check(files, errors) if 'docs/reference-inventory.json' in files else {}
    manifest = ''.join(f'{name}\0{sha(data)}\n' for name, data in sorted(files.items()))
    result = dict(result='fail' if errors else 'pass', mode='staged' if args.staged else 'candidates',
                  file_count=len(files), total_bytes=sum(map(len, files.values())),
                  selection_sha256=sha(manifest.encode()),
                  checker_sha256=sha(Path(__file__).read_bytes()),
                  spdx_counts=dict(sorted(licenses.items())), local_links_checked=links_checked,
                  local_only_links=generated_links, reference=reference, errors=errors)
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(f"{result['result'].upper()}: {len(files)} {result['mode']} files, "
              f"{result['total_bytes'] / 1024 / 1024:.2f} MiB, {links_checked} local links")
        print('SPDX:', ', '.join(f'{key}: {value}' for key, value in sorted(licenses.items())))
        print('Selection SHA-256:', result['selection_sha256'])
        print('Reference:', json.dumps(reference, ensure_ascii=False))
        if generated_links:
            print(f'{len(generated_links)} links refer to excluded local products (not distributed).')
        for error in errors:
            print('ERROR:', error)
    return 1 if errors else 0


if __name__ == '__main__':
    sys.exit(main())
