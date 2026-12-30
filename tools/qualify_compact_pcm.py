#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Re-run imported PCM boundary tests and real filter-chain comparisons."""
import argparse
import csv
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
from qualify_card import ROOT, sha, require
from qualify_audio_economy import compile_test, environment, run


def amplitude(rows, hz, channel):
    # MIT donor tools/compare-card-audio.py, same pinned origin as RTL.
    # Fit sine/cosine with DC and linear drift, rather than offset-biased peaks.
    matrix = [[0.0]*5 for _ in range(4)]
    for i, row in enumerate(rows):
        angle = 2*math.pi*hz*row['tag']/1536000
        vector = [math.sin(angle), math.cos(angle), 1.0, i/len(rows)]
        for j in range(4):
            for k in range(4):
                matrix[j][k] += vector[j]*vector[k]
            matrix[j][4] += vector[j]*row[channel]
    for j in range(4):
        pivot = max(range(j,4), key=lambda k: abs(matrix[k][j]))
        matrix[j], matrix[pivot] = matrix[pivot], matrix[j]
        scale = matrix[j][j]
        require(abs(scale)>1e-12, 'tone fit has a nonzero pivot')
        matrix[j] = [value/scale for value in matrix[j]]
        for k in range(4):
            if k != j:
                scale = matrix[k][j]
                matrix[k] = [x-scale*y for x,y in zip(matrix[k],matrix[j])]
    return math.hypot(matrix[0][4],matrix[1][4])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--negative-controls', action='store_true')
    args = parser.parse_args()
    out = args.output.resolve()
    require(out.is_relative_to(ROOT/'build'), 'output under build/')
    out.mkdir(parents=True, exist_ok=False)
    iv = shutil.which('iverilog') or ROOT/'work/icarus/ucrt64/bin/iverilog.exe'
    vvp = Path(iv).with_name('vvp.exe' if os.name == 'nt' else 'vvp')
    env = environment()
    rtl = ROOT/'rtl/analog/sb_pcm_output.sv'
    tb = ROOT/'tests/sb_pcm_output_tb.sv'
    sources = sorted((ROOT/'rtl/analog').glob('*.sv'))
    tracked = sources + sorted((ROOT/'rtl/analog').glob('*.svh')) + [
        tb, ROOT/'tests/sb_audio_pcm_compare_tb.sv', Path(__file__)]
    before = {p.relative_to(ROOT).as_posix(): sha(p) for p in tracked}
    prior_path = ROOT/'docs/compact-pcm-provenance.json'
    before[prior_path.relative_to(ROOT).as_posix()] = sha(prior_path)
    tracked.append(prior_path)
    prior = json.loads(prior_path.read_text())['prior_evidence']['comparison']['cases']

    def boundary(name, source, rate, failure=False):
        folder = out/name
        folder.mkdir()
        run([iv, '-g2012', '-s', 'sb_pcm_output_tb', f'-Psb_pcm_output_tb.PCM_HZ={rate}',
             '-o', 'test.vvp', source, tb], folder, 'compile.log', env)
        return run([vvp, 'test.vvp'], folder, 'simulation.log', env, 'FATAL' if failure else None)

    results = []
    for rate in (48000, 96000):
        log = boundary(str(rate), rtl, rate)
        require('PASS CARD PCM' in log, 'PCM boundary completion')
        results.append(dict(rate=rate, summary=log.splitlines()[0]))
        print(log.splitlines()[0], flush=True)
    rejected = []
    if args.negative_controls:
        for name, old, new in (
            ('wrong-gain', 'shift=21+', 'shift=20+'),
            ('mute-ignored', "if(volume==0)convert=17'd0;", "if(1'b0)convert=17'd0;"),
            ('positive-wrap', "convert={1'b1,16'h7fff}", "convert={1'b1,value[15:0]}")):
            text = rtl.read_text()
            require(text.count(old) == 1, 'unique mutation '+name)
            mutant = out/(name+'.sv')
            mutant.write_text(text.replace(old, new))
            boundary(name, mutant, 48000, True)
            rejected.append(name)

    exe = compile_test('sb_audio_pcm_compare_tb', out/'compare-compile',
                       sources+[ROOT/'tests/sb_audio_pcm_compare_tb.sv'], env,
                       includes=[ROOT/'rtl/analog'])
    cases = []
    # DSP, OPL, CMS, combined, quarter, half, mute and upper-band response.
    cases_to_run = [(s,h,v,100,0.1) for s,h,v in (
        (0,750,3),(1,750,3),(2,750,3),(3,750,3),(3,750,1),(3,750,2),(1,750,0),(1,18000,3))]
    cases_to_run += [(0,750,3,127,1.0),(1,750,3,127,1.0),(3,750,2,127,1.0)]
    for source, hz, volume, dac, opl in cases_to_run:
        folder = out/f'compare-{source}-{hz}-{volume}-{dac}'
        folder.mkdir()
        log = run([exe, f'+SOURCE={source}', f'+HZ={hz}', f'+VOLUME={volume}',
                   f'+DAC_AMPLITUDE={dac}', f'+OPL_AMPLITUDE={opl}'],
                  folder, 'simulation.log', env)
        require('PASS AUDIO COMPARE' in log, 'filter chain completion')
        with (folder/'pcm.csv').open() as stream:
            rows = list(csv.DictReader(stream))
        new = [{k:int(v) for k,v in r.items() if k!='path'} for r in rows if r['path']=='new']
        old = [{k:int(v) for k,v in r.items() if k!='path'} for r in rows if r['path']=='old']
        require(len(new) == len(old) == 4096, '4096 frames on each path')
        require([r['tag'] for r in new] == [r['tag'] for r in old], 'identical represented sample times')
        if volume == 0:
            require(all(int(r['left']) == int(r['right']) == int(r['clip']) == 0 for r in new), 'mute')
        matches = [c for c in prior if (c['source'],c['hz'],c['volume'],c['dac_amplitude'],c['opl_amplitude']) == (source,hz,volume,dac,opl)]
        channels = {}
        for channel in ('left','right'):
            old_amp = amplitude(old[-2048:], hz, channel)
            new_amp = amplitude(new[-2048:], hz, channel)
            gain = 20*math.log10(new_amp/old_amp) if new_amp and old_amp else None
            channels[channel] = dict(old_amplitude=old_amp,new_amplitude=new_amp,gain_db=gain)
            if matches and gain is not None:
                require(abs(gain-matches[0]['channels'][channel]['gain_dB'])<0.02, 'tone level matches qualified donor')
        case = dict(source=source, hz=hz, volume=volume,dac_amplitude=dac,opl_amplitude=opl,channels=channels,
                    summary=log.splitlines()[0], samples=len(new),
                    peak_left=max(abs(int(r['left'])) for r in new),
                    peak_right=max(abs(int(r['right'])) for r in new),
                    clips=sum(int(r['clip']) for r in new), csv_sha256=sha(folder/'pcm.csv'))
        cases.append(case)
        require(case['clips']==0, 'no clipping including startup for the qualified finite stimuli')
        print(case['summary'], flush=True)
    require(before == {p.relative_to(ROOT).as_posix(): sha(p) for p in tracked}, 'sources unchanged')
    result = dict(result='pass', source_hashes=before, boundary=results,
                  negative_controls_rejected=rejected, comparison=cases,
                  scope='PCM boundary at 48/96 kHz; complete audio chain at 48 kHz; no physical measurement')
    (out/'result.json').write_text(json.dumps(result, indent=2)+'\n')


if __name__ == '__main__':
    main()
