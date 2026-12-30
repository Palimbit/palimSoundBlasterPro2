#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Machine-specific locations of read-only external checkouts.

Tools never hard-code paths of a developer's machine. Each external checkout is
resolved, in order, from:

1. an explicit command-line argument, when the tool offers one;
2. an environment variable (see ``EXTERNAL``);
3. the untracked file ``work/local-paths.json``, e.g.::

       {"mister_core": "D:/src/OlivettiPCS86"}

Paths recorded in validation results are written as portable labels such as
``<mister-core>/build/stage/sys/sys_top.v`` so that published evidence does not
reveal local directory layouts. ``portable`` produces those labels and
``resolve`` turns a label back into a local path.
"""
import json
import os
from pathlib import Path, PureWindowsPath

ROOT = Path(__file__).resolve().parents[1]
LOCAL_CONFIG = ROOT / 'work/local-paths.json'

# Historical label in redacted evidence: <pcs86> is a Palimbit/OlivettiPCS86
# (formerly fpgaMach) checkout at 79f77377, from which earlier OPL2 runs read
# their stage; tools/prepare_opl.py now rebuilds it from the public upstream.
#
# key -> (environment variable, portable label, description)
EXTERNAL = {
    'mister_core': ('PALIM_MISTER_CORE', '<mister-core>',
                    'Palimbit/OlivettiPCS86 MiSTer host core checkout used by stage_mister.py'),
}


def _absolute(value):
    # Lexical: keep junctions/symlinks (e.g. a build folder moved to another
    # drive) inside the checkout they belong to.
    return Path(os.path.abspath(value))


def _configured():
    try:
        return json.loads(LOCAL_CONFIG.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return {}


def external_root(key, override=None):
    """Return the local path of an external checkout, or explain how to set it."""
    variable, _, description = EXTERNAL[key]
    value = override or os.environ.get(variable) or _configured().get(key)
    if not value:
        raise SystemExit(
            f'Missing {description}. Pass it on the command line, set {variable} '
            f'or add "{key}" to {LOCAL_CONFIG.relative_to(ROOT).as_posix()}.')
    return _absolute(value)


def _roots():
    roots = [(ROOT, '<repo>')]
    for key, (variable, label, _) in EXTERNAL.items():
        value = os.environ.get(variable) or _configured().get(key)
        if value:
            roots.append((_absolute(value), label))
    # Longest first, so nested checkouts map to the most specific label.
    return sorted(roots, key=lambda item: len(item[0].as_posix()), reverse=True)


def portable(path):
    """Describe ``path`` relative to a known root, without machine details."""
    path = _absolute(path)
    for root, label in _roots():
        if path == root or path.is_relative_to(root):
            rest = path.relative_to(root).as_posix()
            return label if rest == '.' else f'{label}/{rest}'
    raise ValueError(f'{PureWindowsPath(path).name}: outside the repository and '
                     'configured external checkouts')


def resolve(value):
    """Turn a portable label (or a plain local path) into a local ``Path``."""
    text = str(value)
    if text.startswith('<repo>'):
        return _absolute(ROOT / text[len('<repo>'):].lstrip('/'))
    for key, (_, label, _) in EXTERNAL.items():
        if text.startswith(label):
            return _absolute(external_root(key) / text[len(label):].lstrip('/'))
    return _absolute(text)
