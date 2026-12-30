#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate JT8051 microcode from pinned, GPL-3.0-or-later upstream sources.

No firmware input, no firmware loading, and no third-party build scripts.
Requires an existing official Go toolchain and the pinned reference checkout.
The Sound Blaster Pro 2 card then packs the tables: tools/repack_jt8051_ucode.py.
"""
import argparse,hashlib,json,os,shutil,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
PIN='f64dbe2fd4a93df954d74248bf65b4abe8d97a57'
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--output',type=Path,required=True)
p.add_argument('--go',type=Path)
a=p.parse_args();out=a.output.resolve()
assert out.is_relative_to(ROOT/'build');out.mkdir(parents=True,exist_ok=False)
ref=ROOT/'reference/jtcores'
actual=subprocess.check_output(['git','-c',f'safe.directory={ref.as_posix()}',
    '-C',ref,'rev-parse','HEAD'],text=True).strip()
assert actual==PIN,'Review source changes before updating this pin'
module=ref/'modules/jtframe/src/jtframe'
builder=out/'generator';(builder/'ucode').mkdir(parents=True)
source=module/'ucode/ucode.go'
assert 'SPDX-License-Identifier: GPL-3.0-or-later' in source.read_text()[:160]
shutil.copy2(source,builder/'ucode/ucode.go')
shutil.copy2(module/'go.sum',builder/'go.sum')
(builder/'go.mod').write_text((module/'go.mod').read_text().replace('module jotego/jtframe','module sb-local'))
(builder/'main.go').write_text('package main\nimport("log";"sb-local/ucode")\nfunc main(){ucode.Args.Output="jt8051";ucode.Args.Report=true;if err:=ucode.Make("jt8051","8051.yaml");err!=nil{log.Fatal(err)}}\n')
env=os.environ.copy();temp=out/'tmp';temp.mkdir()
env.update(TEMP=str(temp),TMP=str(temp),TMPDIR=str(temp),GOTOOLCHAIN='local',
    GOPATH=str(ROOT/'work/go-cache'),GOCACHE=str(ROOT/'work/go-cache/build'),
    JTFRAME=str(ref/'modules/jtframe'),MODULES=str(ref/'modules'))
go=a.go or shutil.which('go') or ROOT/'work/go-toolchain/go/bin/go.exe'
exe=out/('ucodegen.exe' if os.name=='nt' else 'ucodegen')
with (out/'generator-build.log').open('w') as log:
    code=subprocess.run([str(go),'build','-buildvcs=false','-mod=readonly','-o',str(exe),'.'],
        cwd=builder,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
assert code==0,(out/'generator-build.log').read_text()[-5000:]
with (out/'generation.log').open('w') as log:
    code=subprocess.run([str(exe)],cwd=out,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
assert code==0
assert not (out/'generation.log').read_text().strip(),'Review cycle report warnings'
files=sorted((ref/'modules/jt8051/hdl').glob('*.v'))+[
    ref/'modules/jt8051/ucode/8051.yaml',source,module/'go.mod',module/'go.sum',
    module/'ucode/ucode.vh',module/'ucode/ucparam.vh']
for path in files[:7]:
    assert 'SPDX-License-Identifier: GPL-3.0-or-later' in path.read_text()[:180]
sha=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
manifest=dict(upstream='https://github.com/jotego/jtcores',commit=PIN,
    core_license='GPL-3.0-or-later',core_modified=False,
    sources={x.relative_to(ref).as_posix():sha(x) for x in files},
    generated={name:sha(out/name) for name in ('jt8051.vh','jt8051_param.vh','jt8051.uc')},
    firmware_used=False)
(out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
print('Prepared unchanged JT8051 and cycle-checked generated microcode:',PIN)
