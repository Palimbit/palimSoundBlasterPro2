#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Replace machine-specific absolute paths in recorded JSON evidence.

Validation summaries written by earlier tool versions recorded absolute paths
of the developer's machine. This tool rewrites only those path strings, as
portable labels (``<repo>``, ``<pcs86>``, ``<mister-core>``), and leaves every
other byte of each JSON file unchanged.

The real prefixes are never stored in the repository. They come from
``work/local-paths.json`` / environment variables (see ``local_paths.py``) plus
``--map PREFIX=LABEL`` for retired locations, e.g. an earlier checkout of this
repository. ``docs/path-redaction.json`` records, per file, the SHA-256 before
and after redaction, so hashes embedded in other evidence files (which refer to
the original bytes) remain traceable.
"""
import argparse
import hashlib
import json
import os
import re
from pathlib import Path

from local_paths import EXTERNAL, ROOT, _configured

MANIFEST = ROOT / 'docs/path-redaction.json'
STRING = re.compile(r'"(?:[^"\\]|\\.)*"')


def prefix_pattern(prefix):
    parts = [re.escape(p) for p in re.split(r'[\\/]+', prefix.rstrip('\\/')) if p]
    # Prefix, then any path continuation up to a delimiter; separators either way.
    return re.compile(r'[\\/]+'.join(parts) + r'(?=$|[\\/"\s\'),;])((?:[\\/]+[^\\/\s"\'),;]*)*)',
                      re.IGNORECASE)


def rules(extra):
    found = []
    for key, (variable, label, _) in EXTERNAL.items():
        value = os.environ.get(variable) or _configured().get(key)
        if value:
            found.append((value, label))
    for item in extra:
        prefix, label = item.rsplit('=', 1)
        found.append((prefix, label))
    # Longest prefix first, so a nested or longer checkout name wins.
    found.sort(key=lambda r: len(r[0]), reverse=True)
    return [(prefix_pattern(p), label) for p, label in found]


def redact_text(text, compiled):
    count = 0

    def fix_string(match):
        nonlocal count
        value = json.loads(match.group(0))
        if not isinstance(value, str):
            return match.group(0)
        new = value
        for pattern, label in compiled:
            new, n = pattern.subn(lambda m: label + re.sub(r'[\\/]+', '/', m.group(1)), new)
            count += n
        return match.group(0) if new == value else json.dumps(new, ensure_ascii=False)

    return STRING.sub(fix_string, text), count


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('files', nargs='+', type=Path, help='JSON files under docs/ or config/')
    p.add_argument('--map', action='append', default=[], metavar='PREFIX=LABEL',
                   help='additional retired prefix, e.g. an earlier checkout of this repo')
    p.add_argument('--check', action='store_true', help='report only; do not write')
    a = p.parse_args()
    compiled = rules(a.map)
    manifest = json.loads(MANIFEST.read_text(encoding='utf-8')) if MANIFEST.exists() else dict(
        schema='palim-path-redaction-v1',
        rule='Absolute local paths in JSON string values were replaced by portable labels; '
             'path separators after a label are normalised to "/". Bytes outside those strings are unchanged.',
        labels={'<repo>': 'this repository (including earlier local checkouts)',
                **{label: desc for _, (_, label, desc) in EXTERNAL.items()}},
        note='Hashes of these files embedded in other evidence refer to original_sha256. '
             'The original bytes remain in the private Git history.',
        files={})
    total = 0
    for path in a.files:
        path = path.resolve()
        rel = path.relative_to(ROOT).as_posix()
        raw = path.read_bytes()
        new, count = redact_text(raw.decode('utf-8'), compiled)
        total += count
        print(f'{rel}: {count} path(s)')
        if count and not a.check:
            data = new.encode('utf-8')
            json.loads(data)
            path.write_bytes(data)
            entry = manifest['files'].setdefault(rel, dict(original_sha256=sha(raw)))
            entry.update(redacted_sha256=sha(data), replacements=entry.get('replacements', 0) + count)
    if not a.check and total:
        manifest['files'] = dict(sorted(manifest['files'].items()))
        MANIFEST.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('total', total)


if __name__ == '__main__':
    main()
