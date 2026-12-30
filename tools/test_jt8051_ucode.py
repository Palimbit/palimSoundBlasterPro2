#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""JT8051 control unit: packed microcode table against the generated one.

Builds the unmodified jt8051_ctrl.v twice, once with the include and table of
tools/repack_jt8051_ucode.py and once (module renamed in a build copy) with
the generated ones, and compares them clock by clock. No firmware input.
"""
import argparse, hashlib, json, os, re, shutil, subprocess
from pathlib import Path
from build_cleanup import remove_compiler_cache
ROOT = Path(__file__).resolve().parents[1]
PIN = 'f64dbe2fd4a93df954d74248bf65b4abe8d97a57'
p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--output', type=Path, required=True)
p.add_argument('--generated', type=Path, default=ROOT / 'build/mcu-deps')
p.add_argument('--packed', type=Path, default=ROOT / 'build/mcu-packed')
p.add_argument('--negative-controls', action='store_true')
a = p.parse_args()
out = a.output.resolve()
assert out.is_relative_to(ROOT / 'build')
out.mkdir(parents=True, exist_ok=False)
env = os.environ.copy()
env['PATH'] = 'C:/msys64/ucrt64/bin;C:/msys64/usr/bin;' + env['PATH']
env['VERILATOR_ROOT'] = (ROOT / 'work/toolchain/ucrt64/share/verilator').as_posix()
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
ref = ROOT / 'reference/jtcores'
head = subprocess.check_output(['git', '-c', f'safe.directory={ref.as_posix()}', '-C', ref, 'rev-parse', 'HEAD'],
                               text=True).strip()
assert head == PIN
control = ref / 'modules/jt8051/hdl/jt8051_ctrl.v'
generated = json.loads((a.generated / 'manifest.json').read_text())
packed = json.loads((a.packed / 'manifest.json').read_text())
assert generated['commit'] == PIN and packed['commit'] == PIN
assert sha(control) == generated['sources']['modules/jt8051/hdl/jt8051_ctrl.v']
assert packed['repack']['input'] == generated['generated']
for folder, manifest in ((a.generated, generated), (a.packed, packed)):
    for name, expected in manifest['generated'].items():
        assert sha(folder / name) == expected, name
entry = lambda text: re.search(r"8'h00: op_pa = \d+'d(\d+);", text)[1]
# (file, change, check that must fail)
CONTROLS = {
    'table-row': ('jt8051_packed.uc', lambda text: flip(text, int(entry((a.packed / 'jt8051.vh').read_text()))),
                  'microcode word differs'),
    'reset-row': ('jt8051.vh', lambda text: once(text, "assign ucode_data = ucode_rst ? 48'b",
                                                 "assign ucode_data = ucode_rst ? 48'b1 ^ 48'b"),
                  'microcode word differs'),
    'reset-row-kept': ('jt8051.vh', lambda text: once(text, "ucode_rst <= 1'b0;", "ucode_rst <= 1'b1;"),
                       'microcode word differs'),
    'opcode-entry': ('jt8051.vh', lambda text: once(text, "8'h74: op_pa = ", "8'h74: op_pa = 1+"),
                     'microcode word differs'),
    'read-one-clock-late': ('jt8051.vh', lambda text: once(text, 'ucode_rom[pnext]', 'ucode_rom[paddr]'),
                            'microcode word differs'),
    'return-address': ('jt8051.vh', lambda text: once(text, "jsr_pret <= paddr+1'd1;", 'jsr_pret <= paddr;'),
                       'microcode word differs'),
}


def once(text, old, new):
    assert text.count(old) == 1, old
    return text.replace(old, new)


def flip(text, row):
    """Invert the last bit of one table row."""
    lines = text.split('\n')
    lines[row] = lines[row][:-1] + ('1' if lines[row][-1] == '0' else '0')
    return '\n'.join(lines)


def simulate(folder, change=None):
    folder.mkdir(parents=True)
    temp = folder / 'tmp'
    temp.mkdir()
    e = dict(env, TEMP=str(temp), TMP=str(temp), TMPDIR=str(temp))
    for name in packed['generated']:
        shutil.copyfile(a.packed / name, folder / name)
    if change:
        name, edit, _ = change
        (folder / name).write_text(edit((folder / name).read_text()), newline='\n')
    shutil.copyfile(a.generated / 'jt8051.uc', folder / 'jt8051.uc')
    shutil.copyfile(a.generated / 'jt8051.vh', folder / 'jt8051_ref.vh')
    text = once(control.read_text(), 'module jt8051_ctrl(', 'module jt8051_ctrl_ref(')
    (folder / 'jt8051_ctrl_ref.v').write_text(once(text, '`include "jt8051.vh"', '`include "jt8051_ref.vh"'),
                                              newline='\n')

    def run(command, log):
        with (folder / log).open('w') as f:
            return subprocess.run([str(x) for x in command], cwd=folder, env=e, stdout=f,
                                  stderr=subprocess.STDOUT).returncode
    args = [ROOT / 'work/toolchain/ucrt64/bin/verilator_bin.exe', '--cc', '--exe', '--main', '--timing', '--assert',
            '-DSIMULATION', '-Wno-fatal', '--top-module', 'jt8051_ucode_tb', '--Mdir', 'obj_dir',
            '-I' + folder.as_posix(), '-CFLAGS', '-std=c++20 -D_GLIBCXX_USE_CXX11_ABI=0',
            control, folder / 'jt8051_ctrl_ref.v', ROOT / 'tests/jt8051_ucode_tb.sv']
    assert run(args, 'compile.log') == 0, (folder / 'compile.log').read_text()[-6000:]
    assert run(['C:/msys64/ucrt64/bin/mingw32-make.exe', '-C', 'obj_dir', '-f', 'Vjt8051_ucode_tb.mk', '-j2'],
               'build.log') == 0, (folder / 'build.log').read_text()[-6000:]
    code = run([folder / 'obj_dir/Vjt8051_ucode_tb.exe'], 'simulation.log')
    remove_compiler_cache(folder)
    return code, (folder / 'simulation.log').read_text()


code, log = simulate(out / 'reference')
assert code == 0 and 'PASS JT8051 UCODE' in log, log[-5000:]
summary = next(x for x in log.splitlines() if x.startswith('PASS JT8051 UCODE'))
result = dict(result='pass', summary=summary, jt8051_commit=PIN, generated=generated['generated'],
              packed=packed['generated'], firmware_used=False, hardware_test=False,
              source_hashes={x.relative_to(ROOT).as_posix(): sha(x) for x in
                             (ROOT / 'tests/jt8051_ucode_tb.sv', ROOT / 'tools/repack_jt8051_ucode.py',
                              Path(__file__).resolve())},
              negative_controls={})
print(summary, flush=True)
if a.negative_controls:
    for name, change in CONTROLS.items():
        code, log = simulate(out / ('negative-' + name), change)
        assert code != 0 and change[2] in log, (name, log[-2500:])
        result['negative_controls'][name] = dict(result='rejected', failed_check=change[2])
        print('REJECTED', name + ':', change[2], flush=True)
(out / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
