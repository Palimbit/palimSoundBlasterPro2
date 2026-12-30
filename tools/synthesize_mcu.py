#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Isolated MCU synthesis with external program ROM; no private firmware input."""
import argparse,hashlib,json,os,shutil,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--output',type=Path,required=True)
p.add_argument('--generated',type=Path,default=ROOT/'build/mcu-deps')
p.add_argument('--quartus',type=Path,default=Path('C:/intelFPGA_lite/21.1/quartus/bin64/quartus_sh.exe'))
p.add_argument('--profiles',action='store_true',help='synthesize the combined menu selector and both implementations')
p.add_argument('--pro2',action='store_true',help='synthesize sb_mcu with the Pro 2 port wiring (PRO2=1)')
a=p.parse_args();out=a.output.resolve()
assert out.is_relative_to(ROOT/'build');out.mkdir(parents=True,exist_ok=False)
env=os.environ.copy();temp=out/'tmp';temp.mkdir();env.update(TEMP=str(temp),TMP=str(temp),TMPDIR=str(temp))
manifest=json.loads((a.generated/'manifest.json').read_text())
ref=ROOT/'reference/jtcores'
for rel,expected in manifest['sources'].items():
    assert hashlib.sha256((ref/rel).read_bytes()).hexdigest()==expected
sources=sorted((ref/'modules/jt8051/hdl').glob('*.v'))+[
    ROOT/'rtl/mcu/sb_mcu.sv',ROOT/'rtl/mcu/sb_mcu_bridge.sv',ROOT/'rtl/mcu/sb_mcu_iram.sv',ROOT/'synth/mcu_area.tcl']
if a.profiles:sources+=[ROOT/'rtl/sb_dsp.sv',ROOT/'rtl/sb_profiles.sv']
hashes=lambda:{x.relative_to(ROOT).as_posix():hashlib.sha256(x.read_bytes()).hexdigest() for x in sources}
before=hashes()
for target in ('cv','civ'):
    folder=out/target;folder.mkdir()
    for name,expected in manifest['generated'].items():
        assert hashlib.sha256((a.generated/name).read_bytes()).hexdigest()==expected
        shutil.copy2(a.generated/name,folder/name)
    command=[str(a.quartus),'-t',str(ROOT/'synth/mcu_area.tcl'),target]
    if a.profiles:command+=['profiles']
    if a.pro2:command+=['pro2']
    with (folder/'quartus.log').open('w') as log:
        code=subprocess.run(command,cwd=folder,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
    assert code==0,(folder/'quartus.log').read_text()[-5000:]
    assert hashes()==before
    (folder/'source_manifest.json').write_text(json.dumps(dict(sources=before,
        generated=manifest['generated'],top='sb_profiles' if a.profiles else 'sb_mcu',
        pro2=a.pro2,external_program_rom=True,firmware_used=False),indent=2)+'\n')
    print((folder/'reports/sb_mcu_area.map.summary').read_text(),flush=True)
