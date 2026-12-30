#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compile and run authored HDL; requires Verilator 5.x and a C++ toolchain."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from build_cleanup import remove_compiler_cache

ROOT = Path(__file__).resolve().parents[1]
p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--output', type=Path, default=ROOT/'build/sim')
p.add_argument('--verilator', type=Path)
p.add_argument('--verilator-root', type=Path)
p.add_argument('--negative-controls', action='store_true')
a = p.parse_args()
out = a.output.resolve()
if not out.is_relative_to(ROOT/'build'):
    p.error('output must be inside project build/')
out.mkdir(parents=True, exist_ok=False)
env = os.environ.copy()
temp = out/'tmp'
temp.mkdir()
env.update(TMP=str(temp), TEMP=str(temp), TMPDIR=str(temp))
if os.name == 'nt':
    env['PATH'] = 'C:/msys64/ucrt64/bin;C:/msys64/usr/bin;' + env['PATH']
local_tool = ROOT/'work/toolchain/ucrt64'
exe = a.verilator or shutil.which('verilator') or local_tool/'bin/verilator_bin.exe'
toolroot = a.verilator_root or (local_tool/'share/verilator' if local_tool.exists() else None)
if toolroot:
    env['VERILATOR_ROOT'] = str(toolroot.resolve()).replace('\\','/')
sources = [ROOT/'rtl/sb_dsp.sv', ROOT/'rtl/sb_byte_bus.sv']
tests = [ROOT/'tests/sb_dsp_tb.sv', ROOT/'tests/sb_byte_bus_tb.sv']

def run(command, folder, log):
    with (folder/log).open('w') as f:
        r = subprocess.run([str(x) for x in command], cwd=folder, env=env,
                           stdout=f, stderr=subprocess.STDOUT)
    return r.returncode

def simulation(name, top, clock=None, replacement=None, expect_failure=None):
    folder = out/name
    folder.mkdir()
    src = list(sources)
    if replacement:
        old, new = replacement
        text = src[0].read_text()
        assert text.count(old) == 1, old
        mutant = folder/'mutant.sv'
        mutant.write_text(text.replace(old,new))
        src[0] = mutant
    args = [exe, '--cc', '--exe', '--main', '--timing', '--assert',
            '--top-module', top, '--Mdir', 'obj_dir', '-Wall', '-Wno-fatal']
    if os.name == 'nt':
        args += ['-CFLAGS', '-std=c++20 -D_GLIBCXX_USE_CXX11_ABI=0']
    if clock: args += [f'-GCLOCK_HZ={clock}']
    args += src + [ROOT/f'tests/{top}.sv']
    assert run(args,folder,'compile.log') == 0, (folder/'compile.log').read_text()[-6000:]
    make = shutil.which('mingw32-make' if os.name == 'nt' else 'make', path=env['PATH'])
    assert make, 'C++ make tool not found'
    assert run([make,'-C','obj_dir','-f',f'V{top}.mk','-j2'],folder,'build.log') == 0, (folder/'build.log').read_text()[-6000:]
    binary = folder/'obj_dir'/f'V{top}{".exe" if os.name == "nt" else ""}'
    code = run([binary],folder,'simulation.log')
    log = (folder/'simulation.log').read_text()
    if expect_failure:
        assert code != 0 and expect_failure in log, log[-3000:]
        summary = f'REJECTED {name}: {expect_failure}'
    else:
        assert code == 0 and 'PASS ' in log, log[-6000:]
        summary = next(x for x in log.splitlines() if x.startswith('PASS '))
    print(summary, flush=True)
    remove_compiler_cache(folder)
    return dict(name=name, clock_hz=clock, result='rejected' if expect_failure else 'pass', summary=summary)

results = [simulation(f'dsp-{clock}', 'sb_dsp_tb', clock) for clock in (50000000,28125000,12000000)]
results += [simulation('bus', 'sb_byte_bus_tb')]
if a.negative_controls:
    results += [simulation('negative-length','sb_dsp_tb',50000000,
        ("{1'b0,io_wdata,arg_low} + 17'd1", "{1'b0,io_wdata,arg_low}"),
        'middle DMA byte')]
    results += [simulation('negative-irq','sb_dsp_tb',50000000,
        ('if (rd && addr_stat) irq <= 0;', 'if (rd && addr_data) irq <= 0;'),
        'reading data does not acknowledge IRQ')]
files=sources+tests+[Path(__file__).resolve(),ROOT/'tools/build_cleanup.py']
result=dict(result='pass', tests=results, physical_board=False,
    provenance='No third-party HDL, firmware, DOS executables or audio assets',
    sources={str(x.relative_to(ROOT)):hashlib.sha256(x.read_bytes()).hexdigest() for x in files})
(out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
