#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare serial and reference audio bit for bit, with local RTL mutations."""
import argparse
import json
import os
from pathlib import Path
import subprocess
from qualify_card import ROOT, sha, require
from build_cleanup import remove_compiler_cache


def environment():
    env = os.environ.copy()
    env['PATH'] = 'C:/msys64/ucrt64/bin;C:/msys64/usr/bin;' + env['PATH']
    env['VERILATOR_ROOT'] = (ROOT/'work/toolchain/ucrt64/share/verilator').as_posix()
    env['MAKEFILES'] = (ROOT/'tools/low_disk_make.mk').as_posix()
    return env


def run(argv, folder, name, env, failure=None):
    with (folder/name).open('w') as stream:
        code = subprocess.run([str(x) for x in argv], cwd=folder, env=env,
                              stdout=stream, stderr=subprocess.STDOUT).returncode
    log = (folder/name).read_text()
    require(code != 0 and failure in log if failure else code == 0, log[-6000:])
    return log


def compile_test(top, folder, sources, env, parameters=(), includes=(), defines=()):
    folder.mkdir(parents=True)
    (folder/'tmp').mkdir()
    env = env.copy()
    env.update(TEMP=str(folder/'tmp'), TMP=str(folder/'tmp'), TMPDIR=str(folder/'tmp'))
    run([ROOT/'work/toolchain/ucrt64/bin/verilator_bin.exe', '--cc', '--exe', '--main',
         '--timing', '--assert', '-Wno-fatal', '--top-module', top, '--Mdir', 'obj_dir',
         '-CFLAGS', '-std=c++20 -D_GLIBCXX_USE_CXX11_ABI=0'] + list(parameters) +
        ['-I'+str(p).replace('\\', '/') for p in includes] + list(defines) + list(sources),
        folder, 'compile.log', env)
    run(['C:/msys64/ucrt64/bin/mingw32-make.exe', '-C', 'obj_dir', '-f', f'V{top}.mk', '-j2'],
        folder, 'build.log', env)
    remove_compiler_cache(folder)
    return folder/f'obj_dir/V{top}.exe'


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--negative-controls', action='store_true')
    a = p.parse_args()
    out = a.output.resolve()
    require(out.is_relative_to(ROOT/'build'), 'output under build/')
    out.mkdir(parents=True, exist_ok=False)
    sources = sorted((ROOT/'rtl/analog').glob('*.sv')) + [ROOT/'tests/sb_audio_economy_tb.sv']
    tracked = sources + sorted((ROOT/'rtl/analog').glob('*.svh')) + [Path(__file__),
        ROOT/'tools/build_cleanup.py', ROOT/'tools/low_disk_make.mk', ROOT/'tools/qualify_card.py']
    before = {f.relative_to(ROOT).as_posix(): sha(f) for f in tracked}
    env = environment()
    runs = []
    negatives = []
    for grid, rate, fs_pow in ((384000,48000,2),(192000,48000,2),(384000,96000,2),(192000,96000,2),(384000,48000,0)):
        folder = out/f'{grid}-{rate}-fs{fs_pow}'
        executable = compile_test('sb_audio_economy_tb', folder, sources, env,
            [f'-GGRID_HZ={grid}', f'-GPCM_HZ={rate}', f'-GFS_POW={fs_pow}'], [ROOT/'rtl/analog'])
        print('RUN ECONOMY', grid, rate, flush=True)
        log = run([executable], folder, 'simulation.log', env)
        require('PASS ECONOMY' in log, 'completion marker')
        summary = next(line for line in log.splitlines() if line.startswith('PASS ECONOMY'))
        print(summary, flush=True)
        runs.append(dict(grid_hz=grid, pcm_hz=rate, fs_pow=fs_pow, summary=summary, result='pass'))
        if a.negative_controls and grid == 384000 and rate == 48000 and fs_pow==2:
            run([executable, '+BAD_SAMPLE=1'], folder, 'negative-oracle.log', env, 'economy PCM/tag/clip differs')
            negatives.append(dict(name='one PCM LSB corruption', result='rejected'))
    if a.negative_controls:
        folder = out/'negative-matrix'
        folder.mkdir()
        source = ROOT/'rtl/analog/sb_audio_output_serial.sv'
        old = 'coeff0=coefficient(setting,long_period,row,col0);'
        require(source.read_text().count(old) == 1, 'unique matrix mutation site')
        mutant = folder/'mutant.sv'
        mutant.write_text(source.read_text().replace(old, 'coeff0=40\'sd0;'))
        selected = [mutant if f == source else f for f in sources]
        executable = compile_test('sb_audio_economy_tb', folder/'compile', selected, env,
            ['-GGRID_HZ=384000', '-GPCM_HZ=48000'], [ROOT/'rtl/analog'])
        run([executable], folder, 'simulation.log', env, 'economy PCM/tag/clip differs')
        negatives.append(dict(name='output network coefficients removed', result='rejected', sha256=sha(mutant)))
    require(before == {f.relative_to(ROOT).as_posix():sha(f) for f in tracked}, 'sources unchanged')
    (out/'result.json').write_text(json.dumps(dict(result='pass', source_hashes=before,
        clock_hz=50000000, runs=runs, negative_controls=negatives,
        sample_error_lsb=0, represented_timestamps_equal=True,
        wall_clock_latency_equal=False, physical_test=False), indent=2)+'\n')


if __name__ == '__main__':
    main()
