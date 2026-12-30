#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Map isolated firmware storage with no ROM image, fitting or board programming."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--quartus', type=Path,
                        default=Path('C:/intelFPGA_lite/21.1/quartus/bin64/quartus_sh.exe'))
    args = parser.parse_args()
    out = args.output.resolve()
    if not out.is_relative_to(ROOT / 'build'):
        parser.error('output must be under project build/')
    out.mkdir(parents=True, exist_ok=False)
    tracked = [ROOT / 'rtl/mcu/sb_firmware_store.sv', ROOT / 'synth/firmware_store_area.tcl', Path(__file__)]
    def hashes():
        return {path.relative_to(ROOT).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest() for path in tracked}
    before = hashes()
    env = os.environ.copy()
    (out / 'tmp').mkdir()
    env.update(TEMP=str(out / 'tmp'), TMP=str(out / 'tmp'), TMPDIR=str(out / 'tmp'))
    results = []
    for target, device in [('cv', '5CSEBA6U23I7'), ('civ55', 'EP4CE55F23C8')]:
        for banks in (1, 2):
            folder = out / f'{target}-{banks}'
            folder.mkdir()
            with (folder / 'quartus.log').open('w') as stream:
                code = subprocess.run([str(args.quartus), '-t', str(ROOT / 'synth/firmware_store_area.tcl'),
                                       target, str(banks)], cwd=folder, env=env,
                                      stdout=stream, stderr=subprocess.STDOUT).returncode
            if code:
                raise RuntimeError((folder / 'quartus.log').read_text()[-5000:])
            report = folder / 'reports/sb_firmware_store_area.map.rpt'
            summary = folder / 'reports/sb_firmware_store_area.map.summary'
            detail = report.read_text()
            text = summary.read_text()
            if '276027' in detail:
                raise RuntimeError('Ambiguous inferred RAM requires implementation review')
            match = re.search(r'Total (?:block )?memory bits\s*:\s*([\d,]+)', text)
            memory_bits = int(match.group(1).replace(',', '')) if match else None
            if memory_bits != banks * 32768:
                raise RuntimeError('Expected exactly one/two inferred 4 KiB memories: ' + text)
            le_match = re.search(r'Total logic elements\s*:\s*([\d,]+)', text)
            alm_match = re.search(r';\s*Estimate of .*?ALMs needed\)?\s*;\s*([\d,]+)', detail)
            if target == 'cv' and alm_match is None:
                raise RuntimeError('Cyclone V estimate missing from detailed map report')
            item = dict(target=target, device=device, banks=banks, memory_bits=memory_bits,
                        logic_elements=int(le_match.group(1).replace(',', '')) if le_match else None,
                        estimated_alms=int(alm_match.group(1).replace(',', '')) if alm_match else None,
                        summary=text, report_sha256=hashlib.sha256(report.read_bytes()).hexdigest())
            results.append(item)
            print(text, flush=True)
    if before != hashes():
        raise RuntimeError('Sources changed during synthesis')
    result = dict(result='pass', sources=before, maps=results, firmware_used=False,
                  scope='isolated host loader and RAM; excludes MCU, sound card and XT',
                  fitter_run=False, timing_closed=False, board_test=False,
                  mist_cyclone_iii_measured=False)
    (out / 'result.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
