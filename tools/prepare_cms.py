#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fetch only the pinned, hash-verified SAA1099 source and license, no ROM."""
import json,urllib.request
from qualify_card import ROOT,sha,require
manifest=json.loads((ROOT/'docs/cms-dependency.json').read_text())
folder=ROOT/'reference/saa1099';folder.mkdir(exist_ok=True)
for name,digest in manifest['files'].items():
    path=folder/name
    if path.exists():require(sha(path)==digest,'existing dependency differs: '+name)
    else:
        relative='rtl/'+name if name.endswith('.sv') else name
        url='https://raw.githubusercontent.com/MiSTer-devel/SAM-Coupe_MiSTer/'+manifest['commit']+'/'+relative
        import hashlib
        data=urllib.request.urlopen(url).read();require(hashlib.sha256(data).hexdigest()==digest,'download digest '+name)
        path.write_bytes(data)
print('Pinned SAA1099 source and license verified; no firmware fetched')
