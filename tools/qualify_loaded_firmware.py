#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Private JT8051 test of firmware loaded via sb_firmware_store, never distributed."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import zlib
from firmware_identity import load_hex
from build_cleanup import remove_compiler_cache

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--creative', type=Path, required=True)
    parser.add_argument('--anchor', type=Path, default=ROOT / 'reference/snark-barker/firmware/sb.hex')
    parser.add_argument('--intel-ram', action='store_true', help='use Icarus and the local Intel RAM model')
    parser.add_argument('--device-family', choices=['Cyclone V', 'Cyclone IV E'], default='Cyclone V')
    args = parser.parse_args()
    out = args.output.resolve()
    if not out.is_relative_to(ROOT / 'build'):
        parser.error('output must be under build/')
    out.mkdir(parents=True, exist_ok=False)
    deps = ROOT / 'build/mcu-deps'
    ref = ROOT / 'reference/jtcores'
    manifest = json.loads((deps / 'manifest.json').read_text())
    for name, digest in manifest['sources'].items():
        if sha(ref / name) != digest:
            raise RuntimeError('JT8051 source differs: ' + name)
    for name, digest in manifest['generated'].items():
        if sha(deps / name) != digest:
            raise RuntimeError('Generated microcode differs: ' + name)
    pins = json.loads((ROOT / 'docs/firmware-provenance.json').read_text())
    images = {}
    rom_hashes = {}
    for name, path in [('creative', args.creative), ('anchor', args.anchor)]:
        decoded = load_hex(path)
        data = bytes(decoded.get(address, 255) for address in range(4096))
        if hashlib.sha256(data).hexdigest() != pins['firmware'][name]['sha256_image_4k_ff']:
            raise RuntimeError('Firmware identity differs: ' + name)
        images[name] = data
        rom_hashes[name] = sha(path)
    sources = sorted((ref / 'modules/jt8051/hdl').glob('*.v')) + [ROOT / name for name in (
        'rtl/mcu/sb_firmware_store.sv', 'rtl/mcu/sb_mcu_iram.sv',
        'rtl/card/sb_card_mcu.sv', 'rtl/card/sb_card_bridge.sv', 'tests/sb_loaded_firmware_tb.sv')]
    tracked = sources + [Path(__file__), ROOT / 'tools/firmware_identity.py',
                        ROOT / 'tools/build_cleanup.py', ROOT / 'tools/low_disk_make.mk',
                        ROOT / 'docs/firmware-provenance.json']
    before = {path.relative_to(ROOT).as_posix(): sha(path) for path in tracked}
    library = Path('C:/intelFPGA_lite/21.1/quartus/eda/sim_lib/altera_mf.v')
    library_hash = sha(library) if args.intel_ram else None
    env = os.environ.copy()
    env['PATH'] = 'C:/msys64/ucrt64/bin;C:/msys64/usr/bin;' + env['PATH']
    env['VERILATOR_ROOT'] = (ROOT / 'work/toolchain/ucrt64/share/verilator').as_posix()
    env['MAKEFILES'] = (ROOT / 'tools/low_disk_make.mk').as_posix()
    tests = []
    for banks in (1, 2):
        for clock in (50000000, 28125000):
            folder = out / f'banks-{banks}-{clock}'
            folder.mkdir()
            (folder / 'tmp').mkdir()
            env.update(TEMP=str(folder / 'tmp'), TMP=str(folder / 'tmp'), TMPDIR=str(folder / 'tmp'))
            for name in manifest['generated']:
                shutil.copy2(deps / name, folder / name)
            for name, data in images.items():
                (folder / f'{name}.mem').write_text(''.join(f'{value:02x}\n' for value in data))

            def command(argv, filename):
                with (folder / filename).open('w') as stream:
                    code = subprocess.run([str(item) for item in argv], cwd=folder, env=env,
                                          stdout=stream, stderr=subprocess.STDOUT).returncode
                log = (folder / filename).read_text()
                if code:
                    raise RuntimeError(log[-5000:])
                return log

            if args.intel_ram:
                command([ROOT / 'work/icarus/ucrt64/bin/iverilog.exe', '-g2012', '-DSIMULATION',
                         '-s', 'sb_loaded_firmware_tb', '-I' + folder.as_posix(),
                         f'-Psb_loaded_firmware_tb.BANKS={banks}', f'-Psb_loaded_firmware_tb.CLOCK_HZ={clock}',
                         '-Psb_loaded_firmware_tb.INTEL_RAM=1',
                         f'-Psb_loaded_firmware_tb.DEVICE_FAMILY="{args.device_family}"',
                         '-o', 'test.vvp'] + sources + [library], 'compile.log')
                execute = [ROOT / 'work/icarus/ucrt64/bin/vvp.exe', 'test.vvp']
            else:
                command([ROOT / 'work/toolchain/ucrt64/bin/verilator_bin.exe', '--cc', '--exe', '--main',
                         '--timing', '--assert', '-DSIMULATION', '-Wno-fatal', '--top-module', 'sb_loaded_firmware_tb',
                         '--Mdir', 'obj_dir', '-I' + folder.as_posix(), '-CFLAGS',
                         '-std=c++20 -D_GLIBCXX_USE_CXX11_ABI=0', f'-GBANKS={banks}', f'-GCLOCK_HZ={clock}'] + sources,
                        'compile.log')
                command(['C:/msys64/ucrt64/bin/mingw32-make.exe', '-C', 'obj_dir', '-f',
                         'Vsb_loaded_firmware_tb.mk', '-j2'], 'build.log')
                remove_compiler_cache(folder)
                execute = [folder / 'obj_dir/Vsb_loaded_firmware_tb.exe']
            log = command(execute + [
                           f'+CRC0={zlib.crc32(images["creative"]):08x}',
                           f'+CRC1={zlib.crc32(images["anchor"]):08x}'], 'simulation.log')
            if 'PASS LOADED MCU' not in log:
                raise RuntimeError(log[-5000:])
            summary = next(line for line in log.splitlines() if line.startswith('PASS '))
            tests.append(dict(banks=banks, clock_hz=clock, result='pass', summary=summary))
            print(summary, flush=True)
    if before != {path.relative_to(ROOT).as_posix(): sha(path) for path in tracked}:
        raise RuntimeError('Sources changed during qualification')
    if args.intel_ram and sha(library) != library_hash:
        raise RuntimeError('External Intel model changed')
    result = dict(result='pass', sources=before, tests=tests,
                  generated_hashes=manifest['generated'], firmware_file_hashes=rom_hashes,
                  firmware_included_in_release=False, physical_test=False,
                  platform_loader_integrated=False, intel_ram=args.intel_ram,
                  device_family=args.device_family if args.intel_ram else None,
                  external_model_sha256=library_hash)
    (out / 'result.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
