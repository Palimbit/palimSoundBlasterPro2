#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the own8086 DOS diagnostic; no ROM, FPGA toolchain or network needed."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
from qualify_card import ROOT, sha, require


def build_probe(output, nasm):
    source = ROOT / 'tools/dos/sbprobe.asm'
    subprocess.run([str(nasm), '-w+error', '-f', 'bin', '-o', str(output / 'SBPROBE.COM'),
                    '-l', str(output / 'SBPROBE.lst'), str(source)], check=True)
    result = {
        'schema': 'snark-dos-probe-build-v1', 'source': source.relative_to(ROOT).as_posix(),
        'source_sha256': sha(source), 'instruction_set': '8086; NASM cpu directive enforced',
        'binary': {'path': 'SBPROBE.COM', 'bytes': (output / 'SBPROBE.COM').stat().st_size,
                   'sha256': sha(output / 'SBPROBE.COM')},
        'nasm': {'version': subprocess.check_output([str(nasm), '-v'], text=True).strip(),
                 'sha256': sha(nasm)},
        'firmware_embedded': False,
    }
    (output / 'build.json').write_text(json.dumps(result, indent=2) + '\n')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--nasm', type=Path,
                        default=Path(shutil.which('nasm') or 'C:/msys64/usr/bin/nasm.exe'))
    args = parser.parse_args()
    output = args.output.resolve()
    require(output.is_relative_to(ROOT / 'build'), 'local build output')
    output.mkdir(parents=True, exist_ok=False)
    print(json.dumps(build_probe(output, args.nasm), indent=2))


if __name__ == '__main__':
    main()
