#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Disaggregated audio and one-MCU card synthesis. No fitting or platform build."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
from qualify_card import ROOT, sha, require


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--compact-only', action='store_true', help='Synthesize compact PCM and one-MCU compact card on both families')
    a = p.parse_args()
    out = a.output.resolve()
    require(out.is_relative_to(ROOT/'build'), 'output under build/')
    out.mkdir(parents=True, exist_ok=False)
    deps = ROOT/'build/mcu-deps'
    manifest = json.loads((deps/'manifest.json').read_text())
    require(manifest['commit']=='f64dbe2fd4a93df954d74248bf65b4abe8d97a57' and not manifest['core_modified'], 'pinned unmodified JT8051')
    for name, digest in manifest['sources'].items():
        require(sha(ROOT/'reference/jtcores'/name)==digest, 'JT8051 '+name)
    for name, digest in manifest['generated'].items():
        require(sha(deps/name)==digest, 'generated '+name)
    tracked = sorted((ROOT/'rtl').rglob('*.sv')) + sorted((ROOT/'rtl').rglob('*.svh')) + [
        ROOT/'synth/production_area.tcl', Path(__file__), ROOT/'tools/qualify_card.py']
    before = {f.relative_to(ROOT).as_posix():sha(f) for f in tracked}
    env = os.environ.copy()
    (out/'tmp').mkdir()
    env.update(TEMP=str(out/'tmp'), TMP=str(out/'tmp'), TMPDIR=str(out/'tmp'))
    runs = []
    for target in ('cv','civ'):
        cases = (('sb_audio_pcm',1),('sb_card_production',1)) if a.compact_only else (
            ('sb_audio_chain',0),('sb_audio_economy',1),('sb_card_production',1),('sb_card_production',0))
        for top, economy in cases:
            folder = out/f'{target}-{top}-{economy}'
            folder.mkdir()
            for name in manifest['generated']:
                shutil.copy2(deps/name, folder/name)
            print('SYNTH', folder.name, flush=True)
            with (folder/'quartus.log').open('w') as stream:
                code = subprocess.run(['C:/intelFPGA_lite/21.1/quartus/bin64/quartus_sh.exe', '-t',
                    str(ROOT/'synth/production_area.tcl'), target, top, str(economy), str(int(a.compact_only))], cwd=folder,
                    env=env, stdout=stream, stderr=subprocess.STDOUT).returncode
            require(code==0, (folder/'quartus.log').read_text()[-6000:])
            report = (folder/'reports/sb_production_area.map.rpt').read_text()
            require('276027' not in report, 'ambiguous RAM inference rejected')
            if top=='sb_card_production':
                require('sb_dsp:' not in report and 'jt8051:' in report, 'MCU present and command prototype absent')
                selected = 'sb_audio_pcm:' if a.compact_only else 'sb_audio_economy:' if economy else 'sb_audio_chain:'
                excluded = {'sb_audio_chain:', 'sb_audio_economy:', 'sb_audio_pcm:'} - {selected}
                require(selected in report and not any(name in report for name in excluded), 'only selected audio elaborated')
            summary = (folder/'reports/sb_production_area.map.summary').read_text()
            print(summary, flush=True)
            runs.append(dict(target=target, top=top, economy=economy, summary=summary,
                report_sha256=sha(folder/'reports/sb_production_area.map.rpt')))
            require(before=={f.relative_to(ROOT).as_posix():sha(f) for f in tracked}, 'sources unchanged')
    (out/'result.json').write_text(json.dumps(dict(result='pass', source_hashes=before,
        jt8051=manifest, runs=runs, clock_hz=50000000, grid_hz=384000, pcm_hz=48000,
        firmware_banks=2, firmware_bytes_embedded=False, external=['OPL2','CMS pair','XT','platform mixer/transport'],
        compact_pcm=a.compact_only,fitter_run=False, timing_closed=False, board_test=False), indent=2)+'\n')


if __name__=='__main__':
    main()
