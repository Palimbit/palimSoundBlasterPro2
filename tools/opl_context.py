# SPDX-License-Identifier: GPL-3.0-or-later
"""Locate and verify the OPL2 sources used by the OPL tests and syntheses.

The synthesizer comes from gtaylormb/opl2_fpga (LGPL-3.0-or-later), prepared
from the pinned upstream by tools/prepare_opl.py into build/opl-deps. The two
GPL-3.0-or-later adapters (register bus and YM3812 timers) live in rtl/opl/adlib/.
Both are checked against config/opl2-dependency.json; nothing is modified.

Until November 2026 the same stage was read from a Palimbit/OlivettiPCS86
(formerly fpgaMach) checkout; the files and hashes are identical, so the
recorded metadata differs only in paths and ``mode``.
"""
import json
from pathlib import Path

from qualify_card import ROOT, require, sha
from local_paths import portable, resolve

MANIFEST = ROOT / 'config/opl2-dependency.json'
DEFAULT_STAGE = ROOT / 'build/opl-deps'


def inspect_context(stage=None):
    """Return (ordered source paths, portable metadata) for the verified OPL2 stage."""
    spec = json.loads(MANIFEST.read_text(encoding='utf-8'))
    folder = resolve(stage) if stage else DEFAULT_STAGE
    if not (folder / 'opl2').is_dir():
        raise RuntimeError(f'No OPL2 stage at {portable(folder)}; run tools/prepare_opl.py first')
    sources = []
    for entry in spec['files']:
        path = folder / entry['staged']
        require(path.is_file() and sha(path) == entry['staged_sha256'],
                'OPL2 stage differs from config/opl2-dependency.json: ' + entry['staged'])
        sources.append(path)
    for name, digest in spec['adapters'].items():
        path = ROOT / name
        require(sha(path) == digest, 'OPL2 adapter differs from manifest: ' + name)
        sources.append(path)
    require(all('GNU Lesser General Public License' in p.read_text(encoding='utf-8')
                for p in sources[:-2]), 'per-file LGPL notice')
    provenance = spec['provenance']
    # Same keys as the historical records, so evidence stays comparable.
    upstream_entries = [dict(path='third_party/opl2_fpga/' + e['upstream'], sha256=e['upstream_crlf_sha256'],
                             staged=e['staged'], staged_sha256=e['staged_sha256'], changes=e['changes'])
                        for e in spec['files']]
    metadata = dict(context_commit=provenance['evidence_commit'], upstream=spec['upstream'],
                    upstream_commit=spec['commit'], pinned_evidence_sha256=provenance['evidence_sha256'],
                    existing_stage=portable(folder), sources={portable(p): sha(p) for p in sources},
                    upstream_entries=upstream_entries,
                    licenses=['LGPL-3.0-or-later synthesis source', 'GPL-3.0-or-later existing bus and timers'],
                    mode='prepared from pinned upstream and recorded patch; verified read-only')
    return sources, metadata
