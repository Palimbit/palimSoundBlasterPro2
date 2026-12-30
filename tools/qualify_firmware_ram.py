#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Four-state qualification of the explicit Intel firmware RAM; no vendor files copied."""
import argparse
import hashlib
import json
from pathlib import Path
import random
import subprocess
import zlib

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--library', type=Path,
                        default=Path('C:/intelFPGA_lite/21.1/quartus/eda/sim_lib/altera_mf.v'))
    parser.add_argument('--iverilog', type=Path, default=ROOT / 'work/icarus/ucrt64/bin/iverilog.exe')
    parser.add_argument('--vvp', type=Path, default=ROOT / 'work/icarus/ucrt64/bin/vvp.exe')
    args = parser.parse_args()
    out = args.output.resolve()
    if not out.is_relative_to(ROOT / 'build'):
        parser.error('output must be under build/')
    out.mkdir(parents=True, exist_ok=False)
    sources = [ROOT / 'rtl/mcu/sb_firmware_store.sv', ROOT / 'tests/sb_firmware_store_tb.sv', args.library]
    tracked = sources[:2] + [Path(__file__)]
    before = {path.relative_to(ROOT).as_posix(): sha(path) for path in tracked}
    vendor_hash = sha(args.library)
    rng = random.Random(0x53424657)
    images = [bytes(rng.randrange(256) for _ in range(4096)) for _ in range(2)]
    tests = []
    for family in ('Cyclone V', 'Cyclone IV E'):
        for banks in (1, 2):
            folder = out / f'{family.replace(" ", "-")}-{banks}'
            folder.mkdir()
            (folder / 'synthetic-images.mem').write_text(''.join(f'{value:02x}\n' for data in images for value in data))

            def command(argv, filename):
                with (folder / filename).open('w') as stream:
                    code = subprocess.run([str(item) for item in argv], cwd=folder,
                                          stdout=stream, stderr=subprocess.STDOUT).returncode
                log = (folder / filename).read_text()
                if code:
                    raise RuntimeError(log[-5000:])
                return log

            command([args.iverilog, '-g2012', '-s', 'sb_firmware_store_tb',
                     '-Psb_firmware_store_tb.INTEL_RAM=1', f'-Psb_firmware_store_tb.BANKS={banks}',
                     f'-Psb_firmware_store_tb.DEVICE_FAMILY="{family}"', '-o', 'test.vvp'] + sources, 'compile.log')
            log = command([args.vvp, 'test.vvp', f'+CRC0={zlib.crc32(images[0]):08x}',
                           f'+CRC1={zlib.crc32(images[1]):08x}',
                           f'+PREFIX_CRC={zlib.crc32(images[1][:10]):08x}'], 'simulation.log')
            if 'PASS FIRMWARE STORE' not in log:
                raise RuntimeError(log[-5000:])
            summary = next(line for line in log.splitlines() if line.startswith('PASS '))
            tests.append(dict(device_family=family, banks=banks, result='pass', summary=summary))
            print(f'{family}: {summary}', flush=True)
    if before != {path.relative_to(ROOT).as_posix(): sha(path) for path in tracked} or sha(args.library) != vendor_hash:
        raise RuntimeError('Sources or external model changed')
    result = dict(result='pass', sources=before, tests=tests, four_state_simulation=True,
                  external_model=dict(file=args.library.as_posix(), sha256=vendor_hash,
                                      distributed=False, version='Quartus Prime Lite 21.1'),
                  firmware_used=False, fitter_run=False, board_test=False)
    (out / 'result.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
