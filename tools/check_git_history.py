#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Audit every blob reachable from the revision that will be published."""
import argparse
import json
from pathlib import PurePosixPath
import re
from check_repository import git, local_only, FORBIDDEN, PRIVATE_KEY


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--revision', default='HEAD')
    args = parser.parse_args()
    rows = git('rev-list','--objects',args.revision).splitlines()
    errors, objects = [], {}
    for row in rows:
        oid, _, raw_name = row.partition(b' ')
        objects[oid.decode()] = raw_name.decode('utf-8')
    request = ('\n'.join(objects)+'\n').encode('ascii')
    details = git('cat-file','--batch',data=request)
    offset, count, size = 0, 0, 0
    private_names = {'sbv202.asm','anchor_modded.asm','jt8051.uc','jt8051.vh','jt8051_param.vh'}
    while offset < len(details):
        end = details.index(b'\n',offset)
        oid, kind, length = details[offset:end].decode().split()
        start = end+1
        content = details[start:start+int(length)]
        offset = start+int(length)+1
        if kind != 'blob':
            continue
        count += 1
        size += len(content)
        name = objects[oid]
        path = PurePosixPath(name)
        if local_only(name) or path.suffix.lower() in FORBIDDEN or path.name.lower() in private_names:
            errors.append(name+': excluded material in reachable history')
        if PRIVATE_KEY.search(content) or re.search(rb'gh[pousr]_[A-Za-z0-9]{30,}',content):
            errors.append(name+': credential-like content')
        if b'\x00' in content or len(content)>10*1024*1024:
            errors.append(name+': binary or oversized blob requires review')
    result = dict(result='fail' if errors else 'pass',revision=args.revision,
                  reachable_blobs=count,total_blob_bytes=size,errors=errors)
    print(json.dumps(result,indent=2))
    return bool(errors)


if __name__ == '__main__':
    raise SystemExit(main())
