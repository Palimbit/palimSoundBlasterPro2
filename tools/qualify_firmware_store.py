#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Qualify host-loaded DSP RAM with synthetic data and independent zlib CRCs."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import shutil
import subprocess
import zlib
from build_cleanup import remove_compiler_cache

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--negative-controls', action='store_true')
    args = parser.parse_args()
    out = args.output.resolve()
    if not out.is_relative_to(ROOT / 'build'):
        parser.error('output must be under project build/')
    out.mkdir(parents=True, exist_ok=False)
    env = os.environ.copy()
    local = ROOT / 'work/toolchain/ucrt64'
    if os.name == 'nt':
        env['PATH'] = 'C:/msys64/ucrt64/bin;C:/msys64/usr/bin;' + env['PATH']
    executable = shutil.which('verilator') or local / 'bin/verilator_bin.exe'
    if local.exists():
        env['VERILATOR_ROOT'] = (local / 'share/verilator').as_posix()
    env['MAKEFILES'] = (ROOT / 'tools/low_disk_make.mk').as_posix()
    sources = [ROOT / 'rtl/mcu/sb_firmware_store.sv', ROOT / 'tests/sb_firmware_store_tb.sv']
    tracked = sources + [Path(__file__), ROOT / 'tools/build_cleanup.py', ROOT / 'tools/low_disk_make.mk']
    hashes = {path.relative_to(ROOT).as_posix(): sha(path) for path in tracked}
    rng = random.Random(0x53424657)
    images = [bytes(rng.randrange(256) for _ in range(4096)) for _ in range(2)]
    crc0, crc1 = [zlib.crc32(data) for data in images]
    results = []

    def run(label, banks, mutation=None, expected_error=None):
        folder = out / label
        folder.mkdir()
        (folder / 'tmp').mkdir()
        env.update(TEMP=str(folder / 'tmp'), TMP=str(folder / 'tmp'), TMPDIR=str(folder / 'tmp'))
        (folder / 'synthetic-images.mem').write_text(''.join(f'{value:02x}\n' for data in images for value in data))
        selected = list(sources)
        if mutation:
            old, new = mutation
            content = sources[0].read_text()
            if content.count(old) != 1:
                raise RuntimeError('Mutation site differs')
            selected[0] = folder / 'mutant.sv'
            selected[0].write_text(content.replace(old, new))

        def command(argv, log):
            with (folder / log).open('w') as stream:
                code = subprocess.run([str(item) for item in argv], cwd=folder, env=env,
                                      stdout=stream, stderr=subprocess.STDOUT).returncode
            return code, (folder / log).read_text()

        argv = [executable, '--cc', '--exe', '--main', '--timing', '--assert', '-Wno-fatal',
                '--top-module', 'sb_firmware_store_tb', '--Mdir', 'obj_dir', f'-GBANKS={banks}']
        if os.name == 'nt':
            argv += ['-CFLAGS', '-std=c++20 -D_GLIBCXX_USE_CXX11_ABI=0']
        code, log = command(argv + selected, 'compile.log')
        if code:
            raise RuntimeError(log[-5000:])
        make = shutil.which('mingw32-make' if os.name == 'nt' else 'make', path=env['PATH'])
        code, log = command([make, '-C', 'obj_dir', '-f', 'Vsb_firmware_store_tb.mk', '-j2'], 'build.log')
        if code:
            raise RuntimeError(log[-5000:])
        remove_compiler_cache(folder)
        binary = folder / ('obj_dir/Vsb_firmware_store_tb' + ('.exe' if os.name == 'nt' else ''))
        code, log = command([binary, f'+CRC0={crc0:08x}', f'+CRC1={crc1:08x}',
                             f'+PREFIX_CRC={zlib.crc32(images[1][:10]):08x}'], 'simulation.log')
        if expected_error:
            if code == 0 or expected_error not in log:
                raise RuntimeError(log[-5000:])
            summary = 'REJECTED ' + label + ': ' + expected_error
        else:
            if code or 'PASS FIRMWARE STORE' not in log:
                raise RuntimeError(log[-5000:])
            summary = next(line for line in log.splitlines() if line.startswith('PASS '))
        item = dict(name=label, banks=banks, result='rejected' if expected_error else 'pass', summary=summary)
        if mutation:
            item['mutant_sha256'] = sha(selected[0])
        results.append(item)
        print(summary, flush=True)

    run('single-bank', 1)
    run('double-bank', 2)
    if args.negative_controls:
        run('negative-crc', 2, ('(crc ^ 32\'hffffffff)==expected_crc', "1'b1"), 'corrupt image is rejected')
        run('negative-live-profile', 2, ('if(cold_reset)active_bank<=requested_bank;', 'active_bank<=requested_bank;'),
            'profile changes require cold reset')
        run('negative-short-image', 2, ("bytes_loaded==13'd4096 &&", "1'b1 &&"),
            'partial image is rejected even with matching prefix CRC')
    if hashes != {path.relative_to(ROOT).as_posix(): sha(path) for path in tracked}:
        raise RuntimeError('Sources changed during qualification')
    result = dict(result='pass', sources=hashes, tests=results,
                  fixtures=[dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest(),
                                 crc32=f'{zlib.crc32(data):08x}') for data in images],
                  firmware_used=False, physical_test=False, platform_loader_integrated=False)
    (out / 'result.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
