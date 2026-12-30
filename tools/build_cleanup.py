# SPDX-License-Identifier: GPL-3.0-or-later
"""Remove only rebuildable compiler caches from a completed local simulation."""
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def remove_compiler_cache(folder):
    folder=Path(folder).resolve()
    assert folder.is_relative_to(ROOT/'build')
    obj=folder/'obj_dir'
    if not obj.exists():return
    files=[p for p in obj.rglob('*') if p.is_file() and p.suffix in ('.gch','.o','.a')]
    assert all(p.resolve().is_relative_to(obj.resolve()) for p in files)
    for path in files:path.unlink()
