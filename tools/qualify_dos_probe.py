#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the actual8086 COM against the production MCU/real firmware via a pipe."""
import argparse
import hashlib
import json
import os
import queue
import re
from pathlib import Path
import shutil
import subprocess
import sys
import threading
from firmware_identity import load_hex
from qualify_card import ROOT, sha, require
from build_dos_probe import build_probe


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--nasm', type=Path, default=Path('C:/msys64/usr/bin/nasm.exe'))
    parser.add_argument('--python-deps', type=Path, default=ROOT / 'work/dos-probe-deps')
    parser.add_argument('--negative-controls', action='store_true')
    args = parser.parse_args()
    out = args.output.resolve()
    require(out.is_relative_to(ROOT / 'build'), 'local output')
    out.mkdir(parents=True, exist_ok=False)
    sys.path.insert(0, str(args.python_deps.resolve()))
    import unicorn
    from unicorn import Uc, UC_ARCH_X86, UC_MODE_16, UC_HOOK_INTR, UC_HOOK_INSN
    from unicorn.x86_const import (UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_ES,
        UC_X86_REG_SS, UC_X86_REG_SP, UC_X86_REG_AX, UC_X86_REG_DX,
        UC_X86_REG_EFLAGS, UC_X86_INS_IN, UC_X86_INS_OUT)
    require(unicorn.__version__ == '2.1.4', 'identified Unicorn version')
    env = os.environ.copy()
    env['PATH'] = 'C:/msys64/ucrt64/bin;C:/msys64/usr/bin;' + env['PATH']
    build = build_probe(out, args.nasm)
    binary = (out / 'SBPROBE.COM').read_bytes()
    deps = ROOT / 'build/mcu-deps'
    metadata = json.loads((deps / 'manifest.json').read_text())
    require(metadata['commit'] == 'f64dbe2fd4a93df954d74248bf65b4abe8d97a57', 'JT pin')
    jt = [ROOT / 'reference/jtcores' / name for name in metadata['sources']
          if Path(name).suffix == '.v' and Path(name).parent.name == 'hdl']
    for name, expected in metadata['sources'].items():
        require(sha(ROOT / 'reference/jtcores' / name) == expected, 'JT source ' + name)
    sources = jt + [ROOT / name for name in ('rtl/card/sb_card_mcu.sv',
        'rtl/card/sb_card_bridge.sv', 'rtl/mcu/sb_mcu_iram.sv', 'tests/sb_dos_probe_server.sv')]
    hashes = {str(path): sha(path) for path in sources + [Path(__file__),
        ROOT / 'tools/build_dos_probe.py', ROOT / 'tools/firmware_identity.py',
        ROOT / 'tools/qualify_card.py', ROOT / 'tools/dos/sbprobe.asm']}
    for name, expected in metadata['generated'].items():
        require(sha(deps / name) == expected, 'generated JT input')
        shutil.copy2(deps / name, out / name)
    compiler = ROOT / 'work/icarus/ucrt64/bin/iverilog.exe'
    with (out / 'compile.log').open('w') as log:
        subprocess.run([str(compiler), '-g2012', '-DSIMULATION', '-I', str(out),
            '-s', 'sb_dos_probe_server', '-o', str(out / 'server.vvp')]
            + [str(path) for path in sources], env=env, stdout=log, stderr=log, check=True)
    firmware = {}
    pins = json.loads((ROOT / 'docs/firmware-provenance.json').read_text())
    for label, source in (('creative', ROOT / 'work/firmware-compare/sbv202.hex'),
                          ('anchor', ROOT / 'reference/snark-barker/firmware/sb.hex')):
        decoded = load_hex(source)
        image = bytes(decoded.get(i, 255) for i in range(4096))
        digest = hashlib.sha256(image).hexdigest()
        require(digest == pins['firmware'][label]['sha256_image_4k_ff'], 'private firmware image')
        folder = out / label
        folder.mkdir()
        shutil.copy2(deps / 'jt8051.uc', folder / 'jt8051.uc')
        (folder / 'program.mem').write_text(''.join(f'{value:02x}\n' for value in image))
        firmware[label] = {'image_sha256': digest, 'source_file_sha256': sha(source)}

    def execute(label, command, expected_exit, fault=None):
        folder = out / label
        folder.mkdir(exist_ok=True)
        log_name = re.sub(r'[^A-Za-z0-9_-]', '_', fault or command.strip().replace('/', '') or 'default')
        log = (folder / ('probe-' + log_name + '.log')).open('w')
        real = label in firmware
        proc = subprocess.Popen([str(compiler.with_name('vvp.exe')), str(out / 'server.vvp')],
            cwd=folder, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, bufsize=1) if real else None
        messages = queue.Queue()
        if proc:
            def collect():
                for value in proc.stdout:
                    messages.put(value)
                messages.put('')
            threading.Thread(target=collect, daemon=True).start()
        def line():
            value = messages.get(timeout=10)
            log.write(value)
            require(bool(value), 'RTL server terminated')
            return value.strip()
        if proc:
            try:
                first = line()
            except Exception:
                proc.kill();proc.wait();log.close()
                raise
            if first != 'READY':
                proc.kill();proc.wait();log.close()
                raise RuntimeError('RTL server startup failed: ' + first)
        cpu = Uc(UC_ARCH_X86, UC_MODE_16)
        base, segment = 0x10000, 0x1000
        cpu.mem_map(0, 0x100000)
        cpu.mem_write(base + 0x100, binary)
        tail = command.encode('ascii')
        cpu.mem_write(base + 0x80, bytes([len(tail)]) + tail + b'\r')
        for register in (UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_ES, UC_X86_REG_SS):
            cpu.reg_write(register, segment)
        cpu.reg_write(UC_X86_REG_SP, 0xfffe)
        cpu.reg_write(UC_X86_REG_EFLAGS, 0x202)
        output, exit_codes = [], []
        state = {'io': 0, 'echoes': 0, 'argument': False, 'echo_pending': False,
                 'corrupted': False, 'cycles': 0}
        def transact(op, port, data=0):
            require(port in (0x226, 0x22a, 0x22c, 0x22e), 'unexpected I/O port')
            state['io'] += 1
            if not proc:
                require(fault == 'absent', 'help/usage must not access hardware')
                return 0xff
            proc.stdin.write(f'{op:x} {port:x} {data:x}\n')
            proc.stdin.flush()
            fields = line().split()
            require(len(fields) == 3 and fields[0] == 'R', 'RTL transaction response')
            state['cycles'] = int(fields[2])
            return int(fields[1], 16)
        def read(_cpu, port, size, _data):
            require(size == 1, 'byte I/O only')
            if fault == 'busy' and port == 0x22c:
                state['io'] += 1
                return 0xff
            if fault == 'no-data' and port == 0x22e:
                state['io'] += 1
                return 0
            value = transact(0, port)
            if port == 0x22a and state['echo_pending']:
                state['echoes'] += 1
                state['echo_pending'] = False
                if fault == 'echo' and not state['corrupted']:
                    state['corrupted'] = True
                    value ^= 1
            return value
        def write(_cpu, port, size, value, _data):
            require(size == 1, 'byte I/O only')
            transact(1, port, value)
            if port == 0x22c:
                if state['argument']:
                    state['argument'] = False
                    state['echo_pending'] = True
                elif value == 0xe0:
                    state['argument'] = True
        def interrupt(_cpu, number, _data):
            require(number == 0x21, 'DOS int21 only')
            ax, dx = cpu.reg_read(UC_X86_REG_AX), cpu.reg_read(UC_X86_REG_DX)
            function = ax >> 8
            if function == 9:
                data = bytes(cpu.mem_read(base + dx, 4096))
                require(b'$' in data, 'terminated DOS string')
                output.append(data.split(b'$', 1)[0].decode('ascii'))
            elif function == 2:
                output.append(chr(dx & 255))
            elif function == 0x4c:
                exit_codes.append(ax & 255)
                cpu.emu_stop()
            else:
                raise RuntimeError('unexpected DOS service; no filesystem access allowed')
        cpu.hook_add(UC_HOOK_INSN, read, None, 1, 0, UC_X86_INS_IN)
        cpu.hook_add(UC_HOOK_INSN, write, None, 1, 0, UC_X86_INS_OUT)
        cpu.hook_add(UC_HOOK_INTR, interrupt)
        try:
            cpu.emu_start(base + 0x100, base + 0x100 + len(binary), count=2_000_000)
            require(exit_codes == [expected_exit], f'exit status {exit_codes}: {"".join(output)}')
            if expected_exit == 0 and real:
                require(state['echoes'] == 256 and 'PASS:' in ''.join(output), 'complete DSP test')
        finally:
            if proc:
                if proc.poll() is None:
                    proc.stdin.write('2 0 0\n');proc.stdin.flush()
                    try:
                        proc.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        proc.kill();proc.wait()
                        raise
                require(proc.returncode == 0, 'RTL server exit')
            log.close()
        result = {'profile': label, 'command_tail': command, 'fault': fault,
                  'exit_code': exit_codes[0], 'stdout': ''.join(output), **state}
        print('PASS DOS probe', label, command or '(default)', fault or '', 'exit', expected_exit, flush=True)
        return result

    cases = [execute('creative', ' /C', 0), execute('anchor', ' /A', 0),
             execute('creative', '', 0), execute('anchor', '', 0),
             execute('help', ' /?', 0), execute('usage', ' /X', 2),
             execute('usage-tail', ' /C extra', 2)]
    negatives = []
    if args.negative_controls:
        negatives = [execute('creative', ' /A', 4), execute('anchor', ' /C', 4),
                     execute('creative', ' /C', 3, 'busy'),
                     execute('creative', ' /C', 1, 'no-data'),
                     execute('creative', ' /C', 5, 'echo'),
                     execute('absent', '', 1, 'absent')]
    require(hashes == {name: sha(Path(name)) for name in hashes}, 'inputs unchanged')
    result = {'schema': 'snark-dos-probe-validation-v1', 'date': '2026-10-25', 'result': 'pass',
        'source_hashes': hashes, 'firmware': firmware, 'cases': cases, 'negative_controls': negatives,
        'binary': build['binary'], 'nasm': build['nasm'], 'build_receipt_sha256': sha(out / 'build.json'),
        'generated_mcu_hashes': metadata['generated'], 'jt8051_commit': metadata['commit'],
        'unicorn': {'version': unicorn.__version__, 'upstream': 'https://www.unicorn-engine.org/',
                    'file_hashes': {path.relative_to(args.python_deps.resolve()).as_posix(): sha(path)
                        for path in args.python_deps.resolve().rglob('*') if path.is_file() and path.suffix in ('.dll', '.py')}},
        'scope': 'actual8086 diagnostic binary in Unicorn; DOS console/exit shim; actual production MCU RTL, unmodified JT8051 and private firmware; no complete PC/DOS kernel, DMA/PIC/loader or audio backend',
        'post_access_idle_clock_cycles': 250, 'rtl_clock_hz': 50000000,
        'x86_cycle_accuracy': False, 'board_test': False}
    (out / 'result.json').write_text(json.dumps(result, indent=2) + '\n')


if __name__ == '__main__':
    main()
