#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run isolated Quartus Analysis & Synthesis, never fit or program a board."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import shutil
import subprocess

ROOT=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--output',type=Path,default=ROOT/'build/area-qualified')
p.add_argument('--quartus',type=Path)
a=p.parse_args()
out=a.output.resolve()
assert out.is_relative_to(ROOT/'build')
out.mkdir(parents=True,exist_ok=False)
exe=a.quartus or shutil.which('quartus_sh') or Path('C:/intelFPGA_lite/21.1/quartus/bin64/quartus_sh.exe')
env=os.environ.copy()
temp=out/'tmp';temp.mkdir()
env.update(TEMP=str(temp),TMP=str(temp),TMPDIR=str(temp))
sources=[ROOT/'rtl/sb_dsp.sv',ROOT/'rtl/sb_byte_bus.sv',ROOT/'synth/area.tcl']
hashes=lambda:{x.relative_to(ROOT).as_posix():hashlib.sha256(x.read_bytes()).hexdigest() for x in sources}
before=hashes()
for target in ('cv','civ'):
    folder=out/target;folder.mkdir()
    command=[str(exe),'-t',str(ROOT/'synth/area.tcl'),target]
    with (folder/'quartus.log').open('w') as f:
        result=subprocess.run(command,cwd=folder,env=env,stdout=f,stderr=subprocess.STDOUT)
    assert result.returncode==0,(folder/'quartus.log').read_text()[-6000:]
    assert hashes()==before,'Sources changed during synthesis'
    (folder/'source_manifest.json').write_text(json.dumps(dict(sources=before,command=command),indent=2)+'\n')
    print((folder/'reports/sb_area.map.summary').read_text(),flush=True)
