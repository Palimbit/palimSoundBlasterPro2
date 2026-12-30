#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""ADPCM/control trace comparison; isolated ROMs, no silicon-fidelity assertion."""
import argparse, csv, hashlib, json, os, shutil, statistics, struct, subprocess
from pathlib import Path
from firmware_identity import load_hex
from build_cleanup import remove_compiler_cache

ROOT = Path(__file__).resolve().parents[1]
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()

def require(ok, message):
    if not ok:
        raise AssertionError(message)

def difference(left, right):
    count = sum(a != b for a, b in zip(left, right)) + abs(len(left)-len(right))
    first = next((i for i, (a, b) in enumerate(zip(left, right)) if a != b), None)
    if first is None and len(left) != len(right): first = min(len(left), len(right))
    return dict(equal=count == 0, mismatching_samples=count, first_mismatch=first,
                left_count=len(left), right_count=len(right),
                first_values=None if first is None else dict(
                    left=left[first] if first < len(left) else None,
                    right=right[first] if first < len(right) else None))

def read_trace(path):
    with path.open(newline='') as stream:
        rows = list(csv.DictReader(stream))
    for row in rows:
        for key in ('case', 'cycle', 'oscillator', 'value'): row[key] = int(row[key])
    return rows

def dac(rows, case):
    return [r['value'] for r in rows if r['case'] == case and r['event'] == 'dac']

def make_cases():
    # Original synthetic stimulus, not music, ROM data, or captured output.
    payload = list(range(256)) + [0x77]*16 + [0xff]*16 + [0]*16 + [0x55,0xaa]*16
    cases = [dict(name='4bit-hand-arithmetic', command=0x75, factor=2,
                  codec=1, data=[128,0x12,0x34], expected=[128,129,131,134,138])]
    for command, factor, codec, name in ((0x75,2,1,'4bit'), (0x77,3,2,'2.6bit'), (0x17,4,3,'2bit')):
        for reference in (128, 0, 255):
            cases.append(dict(name=f'{name}-reference-{reference}',command=command,
                              factor=factor,codec=codec,data=[reference]+payload))
    return cases

def stimulus(cases, path):
    path.write_text(str(len(cases))+'\n'+''.join(
        f"{c['command']} {len(c['data'])} {c['factor']}\n"+
        ' '.join(f'{b:02x}' for b in c['data'])+'\n' for c in cases))

def ffmpeg_decode(ffmpeg, case, folder):
    # VOC type-1 container, mono, 10000 Hz. No codec implementation is copied.
    version = 0x114
    header = b'Creative Voice File\x1a'+struct.pack('<HHH',26,version,(~version+0x1234)&65535)
    block = bytes([156,case['codec']])+bytes(case['data'])
    voc = folder/(case['name']+'.voc'); pcm = folder/(case['name']+'.s16')
    voc.write_bytes(header+b'\x01'+len(block).to_bytes(3,'little')+block+b'\0')
    result = subprocess.run([str(ffmpeg),'-v','error','-y','-i',str(voc),
        '-acodec','pcm_s16le','-f','s16le',str(pcm)],capture_output=True,text=True)
    require(result.returncode == 0, result.stderr)
    raw = struct.unpack('<'+'h'*(pcm.stat().st_size//2),pcm.read_bytes())
    # FFmpeg SBPro outputs 7-bit signed amplitude (128 per unsigned DAC unit).
    # Keep fractions if present: no lossy rounding to hide mismatches.
    return [x/128+128 for x in raw]

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--creative',type=Path,required=True)
    p.add_argument('--anchor',type=Path,default=ROOT/'reference/snark-barker/firmware/sb.hex')
    p.add_argument('--ffmpeg',type=Path,default=Path('C:/ffmpeg/bin/ffmpeg.exe'))
    p.add_argument('--clocks',type=int,nargs='+',default=[50000000,28125000])
    a=p.parse_args();out=a.output.resolve()
    require(out.is_relative_to(ROOT/'build'),'output must be under project build')
    out.mkdir(parents=True,exist_ok=False)
    cases=make_cases();(out/'cases.json').write_text(json.dumps(cases,indent=2)+'\n')
    env=os.environ.copy();env['PATH']='C:/msys64/ucrt64/bin;C:/msys64/usr/bin;'+env['PATH']
    env['VERILATOR_ROOT']=(ROOT/'work/toolchain/ucrt64/share/verilator').as_posix()
    ref=ROOT/'reference/jtcores';generated=ROOT/'build/mcu-deps'
    git=lambda *args:subprocess.check_output(['git','-c',f'safe.directory={ref.as_posix()}',
        '-C',str(ref),*args],text=True).strip()
    require(git('rev-parse','HEAD')=='f64dbe2fd4a93df954d74248bf65b4abe8d97a57','core pin')
    sources=sorted((ref/'modules/jt8051/hdl').glob('*.v'))+[
        ROOT/'rtl/mcu/sb_mcu.sv',ROOT/'rtl/mcu/sb_mcu_bridge.sv',ROOT/'rtl/mcu/sb_mcu_iram.sv',
        ROOT/'tests/sb_fidelity_tb.sv']
    require(len(sources)==10,'expected source set')
    for source in sources[:6]:
        rel=source.relative_to(ref).as_posix()
        committed=subprocess.check_output(['git','-c',f'safe.directory={ref.as_posix()}',
            '-C',str(ref),'show','HEAD:'+rel])
        require(source.read_bytes().replace(b'\r\n',b'\n')==committed.replace(b'\r\n',b'\n'),
                'core file changed: '+rel)
    manifest=json.loads((generated/'manifest.json').read_text())
    for name,digest in manifest['generated'].items(): require(sha(generated/name)==digest,'microcode hash')
    (out/'oracle').mkdir()
    oracle={c['name']:ffmpeg_decode(a.ffmpeg,c,out/'oracle') for c in cases}
    ffversion=subprocess.check_output([str(a.ffmpeg),'-version'],text=True).splitlines()[0]
    runs=[];traces={}
    def run(command,folder,log):
        with (folder/log).open('w') as stream:
            code=subprocess.run([str(x) for x in command],cwd=folder,env=env,
                                stdout=stream,stderr=subprocess.STDOUT).returncode
        require(code==0,(folder/log).read_text()[-5000:])
    for clock in a.clocks:
        compilation=out/f'compile-{clock}';compilation.mkdir();(compilation/'tmp').mkdir()
        env.update(TEMP=str(compilation/'tmp'),TMP=str(compilation/'tmp'),TMPDIR=str(compilation/'tmp'))
        for name in manifest['generated']: shutil.copy2(generated/name,compilation/name)
        run([ROOT/'work/toolchain/ucrt64/bin/verilator_bin.exe','--cc','--exe','--main',
             '--timing','--assert','-DSIMULATION','-Wno-fatal','--top-module','sb_fidelity_tb',
             '--Mdir','obj_dir','-I'+compilation.as_posix(),'-CFLAGS',
             '-std=c++20 -D_GLIBCXX_USE_CXX11_ABI=0',f'-GCLOCK_HZ={clock}']+sources,compilation,'compile.log')
        run(['C:/msys64/ucrt64/bin/mingw32-make.exe','-C','obj_dir','-f','Vsb_fidelity_tb.mk','-j2'],
            compilation,'build.log')
        executable=compilation/'obj_dir/Vsb_fidelity_tb.exe'
        remove_compiler_cache(compilation)
        for label,firmware in (('creative',a.creative),('anchor',a.anchor)):
            folder=out/f'{label}-{clock}';folder.mkdir();stimulus(cases,folder/'stimulus.txt')
            shutil.copy2(generated/'jt8051.uc',folder/'jt8051.uc')
            image=load_hex(firmware)
            (folder/'program.mem').write_text(''.join(f'{image.get(i,255):02x}\n' for i in range(4096)))
            run([executable],folder,'simulation.log');rows=read_trace(folder/'trace.csv')
            require('PASS FIDELITY HARNESS' in (folder/'simulation.log').read_text(),'harness pass marker')
            require(dac(rows,0)==cases[0]['expected'],'independent hand arithmetic vector')
            require(dac(rows,100)==[0x21,0x65,0xa9,0xed],'PCM pause/resume byte order')
            require(dac(rows,101)==[0x20,0x60,0xa0,0xe0],'auto-init exit byte order')
            comparisons=[]
            for index,case in enumerate(cases):
                observed=dac(rows,index)
                times=[r['oscillator'] for r in rows if r['case']==index and r['event']=='dac']
                intervals=[b-a for a,b in zip(times[1:],times[2:])] # reference setup is asynchronous
                comparisons.append(dict(name=case['name'],ffmpeg=difference(observed,oracle[case['name']]),
                    sample_count=len(observed),oscillator_intervals=dict(min=min(intervals),max=max(intervals),
                    median=statistics.median(intervals))))
            resets=[];pulse_ticks=[];start_tick=None
            for row in rows:
                if row['event']=='reset_release': start_tick=row['cycle']
                if row['event']=='reset_aa':
                    resets.append(dict(case=row['case'],cycles=row['cycle']-start_tick,
                                       microseconds=(row['cycle']-start_tick)*1e6/clock))
                if row['event']=='busy':
                    if row['value']: pulse_ticks.append([row['oscillator'],None])
                    elif pulse_ticks and pulse_ticks[-1][1] is None: pulse_ticks[-1][1]=row['oscillator']
            widths=[b-a for a,b in pulse_ticks if b is not None]
            result=dict(profile=label,clock_hz=clock,firmware_file_sha256=sha(firmware),
                trace_sha256=sha(folder/'trace.csv'),harness='pass',hand_arithmetic='pass',
                adpcm= comparisons,reset_to_aa=resets,
                busy_pulse_oscillators=dict(min=min(widths),max=max(widths),median=statistics.median(widths)),
                control_cases=['D0/D4 pause/resume','DA current-block auto-init exit'])
            runs.append(result);traces[label,clock]=rows
            (folder/'result.json').write_text(json.dumps(result,indent=2)+'\n')
            print(label,clock,'harness/manual vector PASS; FFmpeg differential recorded',flush=True)
        if clock==a.clocks[0]:
            original=out/f'creative-{clock}';mutant=out/'negative-nibble-order';mutant.mkdir()
            for name in ('program.mem','stimulus.txt','jt8051.uc'): shutil.copy2(original/name,mutant/name)
            run([executable,'+NEGATIVE=1'],mutant,'simulation.log')
            require(dac(read_trace(mutant/'trace.csv'),0)!=cases[0]['expected'],'nibble mutation must be rejected')
            # Negative control for counting only changed DAC values.
            repeated=dac(traces['creative',clock],1)
            dropped=[v for i,v in enumerate(repeated) if i==0 or v!=repeated[i-1]]
            require(not difference(repeated,dropped)['equal'],'lost repeated samples must be rejected')
            (mutant/'rejection.json').write_text(json.dumps(dict(
                nibble_order='rejected by manual arithmetic vector',
                changed_only='rejected by full-sample comparator',
                complete_count=len(repeated),changed_only_count=len(dropped)),indent=2)+'\n')
    cross=[]
    for clock in a.clocks:
        cross.append(dict(clock_hz=clock,cases=[dict(name=c['name'],comparison=difference(
            dac(traces['creative',clock],i),dac(traces['anchor',clock],i))) for i,c in enumerate(cases)]))
    clock_cross=[]
    for label in ('creative','anchor'):
        for clock in a.clocks[1:]:
            for i,c in enumerate(cases):
                comparison=difference(dac(traces[label,a.clocks[0]],i),dac(traces[label,clock],i))
                require(comparison['equal'],'sample sequence changes with system clock')
                clock_cross.append(dict(profile=label,clock_hz=clock,case=c['name'],comparison=comparison))
    hashes={p.relative_to(ROOT).as_posix():sha(p) for p in sources+[
        Path(__file__),ROOT/'tools/firmware_identity.py',ROOT/'tools/build_cleanup.py']}
    result=dict(harness_result='pass',source_hashes=hashes,generated_hashes=manifest['generated'],
        core_commit=git('rev-parse','HEAD'),ffmpeg=dict(version=ffversion,executable_sha256=sha(a.ffmpeg),
        role='independent software comparison, not silicon oracle',
        documentation_consulted='https://www.ffmpeg.org/doxygen/8.1/adpcm_8c_source.html',
        normalization='s16 / 128 + 128'),
        stimulus_sha256=sha(out/'cases.json'),runs=runs,cross_firmware=cross,
        cross_clock=clock_cross,negative_controls=['nibble-order rejected','changed-only rejected'],
        hardware_test=False,silicon_timing_validated=False,rtl_changed=False)
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    print('PASS harness, manual vector, cross-clock and negative controls; differential results are observations',flush=True)

if __name__=='__main__': main()
