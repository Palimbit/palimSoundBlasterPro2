#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay private DSP ROMs on an independent C 8051, compare all ADPCM samples."""
import argparse,csv,json,os,subprocess
from pathlib import Path
from qualify_fidelity import ROOT,sha,require,difference
from firmware_identity import load_hex

PIN='5dc681275151c4a5d7b85ec9ff4ceb1b25abd5a8'
REF=ROOT/'reference/emu8051'
PAYLOAD=[0x80,0x12,0x37,0x55,0xab,0xee,0x90,0x71,0x24,0x62,0xcd,0x0f,0x83,0x59,0xa6,0x47,0xd8,0x35]
IDS=[mode*10+v for mode in range(3) for v in range(4)]

def rows(path):
    with path.open(newline='') as stream: result=list(csv.DictReader(stream))
    for row in result:
        for key in row:
            if key!='event':row[key]=int(row[key])
    return result

def samples(trace,case):return [r['value'] for r in trace if r['case']==case and r['event']=='dac']

def boundary_window(trace,case):
    selected=[r for r in trace if r['case']==case]
    grants=[i for i,r in enumerate(selected) if r['event']=='ack']
    require(len(grants)==18,'same eighteen DMA bytes per arrangement')
    window=selected[grants[9]:grants[10]]
    return dict(first_byte_samples=[r['value'] for r in window if r['event']=='dac'],
        r3_at_first_sample=next(r['r3'] for r in window if r['event']=='dac'),
        r3_transitions=[dict(pc_after=r['pc'],value=r['value']) for r in window if r['event']=='r3'])

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',required=True,type=Path)
    p.add_argument('--creative',required=True,type=Path)
    p.add_argument('--anchor',type=Path,default=ROOT/'reference/snark-barker/firmware/sb.hex')
    a=p.parse_args();out=a.output.resolve()
    require(out.is_relative_to(ROOT/'build'),'output under build');out.mkdir(parents=True,exist_ok=False)
    git=lambda *args:subprocess.check_output(['git','-c',f'safe.directory={REF.as_posix()}',
        '-C',str(REF),*args],text=True).strip()
    require(git('rev-parse','HEAD')==PIN,'independent core commit')
    upstream=[REF/name for name in ('core.c','opcodes.c','disasm.c','emu8051.h')]
    for path in upstream:
        text=path.read_text();require('Copyright 2006 Jari Komppa' in text[:200],'file copyright')
        require('the MIT License' in text[:2200],'file license')
        committed=subprocess.check_output(['git','-c',f'safe.directory={REF.as_posix()}',
            '-C',str(REF),'show','HEAD:'+path.name])
        require(committed.replace(b'\r\n',b'\n')==path.read_bytes().replace(b'\r\n',b'\n'),'core modified')
    baseline_path=ROOT/'docs/streams-validation.json';baseline=json.loads(baseline_path.read_text())
    for rel,digest in baseline['source_hashes'].items():require(sha(ROOT/rel)==digest,'baseline source '+rel)
    for name,digest in baseline['evidence_hashes'].items():
        require(sha(ROOT/'docs/streams-evidence'/name)==digest,'baseline evidence '+name)
    tracked=upstream+[REF/'LICENSE',ROOT/'tests/sb_independent.c',Path(__file__),
        ROOT/'tools/qualify_fidelity.py',ROOT/'tools/firmware_identity.py',baseline_path]
    before={path.relative_to(ROOT).as_posix():sha(path) for path in tracked}
    env=os.environ.copy();env['PATH']='C:/msys64/ucrt64/bin;C:/msys64/usr/bin;'+env['PATH']
    (out/'tmp').mkdir();env.update(TEMP=str(out/'tmp'),TMP=str(out/'tmp'),TMPDIR=str(out/'tmp'))
    executable=out/'independent.exe'
    command=['C:/msys64/ucrt64/bin/gcc.exe','-std=c11','-O2','-Wall','-Wextra','-I',str(REF),
        str(ROOT/'tests/sb_independent.c')]+[str(x) for x in upstream if x.suffix=='.c']+['-o',str(executable)]
    with (out/'compile.log').open('w') as f:
        code=subprocess.run(command,cwd=out,env=env,stdout=f,stderr=subprocess.STDOUT).returncode
    require(code==0,(out/'compile.log').read_text()[-5000:])
    def replay(label,data):
        folder=out/label;folder.mkdir()
        (folder/'program.bin').write_bytes(data)
        (folder/'stimulus.bin').write_bytes(bytes(PAYLOAD))
        with (folder/'simulation.log').open('w') as f:
            code=subprocess.run([str(executable),'program.bin','stimulus.bin'],cwd=folder,env=env,
                stdout=f,stderr=subprocess.STDOUT).returncode
        require(code==0,(folder/'simulation.log').read_text()[-5000:])
        require('PASS INDEPENDENT cases=12' in (folder/'simulation.log').read_text(),'pass marker')
        return folder,rows(folder/'trace.csv')
    results=[];originals={};traces={};initializers={}
    for label,firmware in (('creative',a.creative),('anchor',a.anchor)):
        image=load_hex(firmware);data=bytes(image.get(i,255) for i in range(4096))
        originals[label]=data;folder,trace=replay(label,data);traces[label]=trace;comparisons=[]
        for clock in (50000000,28125000):
            path=ROOT/f'docs/streams-evidence/{label}-{clock}-trace.csv';expected=rows(path)
            for case in IDS:
                comparisons.append(dict(clock_hz=clock,case=case,comparison=difference(
                    samples(trace,case),samples(expected,case))))
        entry=dict(profile=label,firmware_file_sha256=sha(firmware),trace_sha256=sha(folder/'trace.csv'),
            comparisons=comparisons,all_samples_match=all(c['comparison']['equal'] for c in comparisons),
            boundary_windows=[dict(case=case,**boundary_window(trace,case)) for case in IDS])
        require(entry['all_samples_match'],'independent sample mismatch: '+label)
        # First R3 assignment after the prefetched continuation byte. The event
        # carries PC after execution; MOV Rn,#immediate is two bytes. No ROM
        # opcode/data sequence is embedded in this tool or released as a patch.
        window=boundary_window(trace,1)
        initializer=window['r3_transitions'][0]
        address=initializer['pc_after']-1
        require(data[address]==initializer['value'],'R3 immediate matches trace')
        initializers[label]=dict(immediate_address=address,loaded_count=initializer['value'])
        (folder/'result.json').write_text(json.dumps(entry,indent=2)+'\n');results.append(entry)
        print(label,'independent replay complete; identical to JT8051:',entry['all_samples_match'],flush=True)
    probes=[]
    for label,count,name in (('creative',2,'creative-count-2'),('creative',3,'creative-count-3'),
                             ('anchor',3,'anchor-count-3')):
        data=bytearray(originals[label]);address=initializers[label]['immediate_address'];data[address]=count
        require(sum(a!=b for a,b in zip(data,originals[label]))==1,'single byte causal intervention')
        folder,trace=replay(name,data)
        against_original=difference(samples(trace,1),samples(traces[label],1))
        require(not against_original['equal'],'causal edit must be detected against original')
        target=samples(traces['anchor'],1) if count==2 else samples(traces[label],0)
        expected=difference(samples(trace,1),target)
        require(expected['equal'],'counter-only edit should explain continuation sample sequence')
        unchanged=[dict(case=case,comparison=difference(samples(trace,case),samples(traces[label],case)))
                   for case in IDS if case!=1]
        require(all(c['comparison']['equal'] for c in unchanged),'edit leaks into unrelated arrangements')
        entry=dict(name=name,original_profile=label,changed_bytes=1,immediate_address=address,
            original_count=initializers[label]['loaded_count'],experimental_count=count,
            trace_sha256=sha(folder/'trace.csv'),private_rom_sha256=sha(folder/'program.bin'),
            comparison_to_original=against_original,
            expected_target='anchor original continuation' if count==2 else 'same ROM original continuous block',
            target_comparison=expected,other_cases_unchanged=unchanged,firmware_published=False)
        (folder/'result.json').write_text(json.dumps(entry,indent=2)+'\n');probes.append(entry)
        print(name,'one-byte causal probe confirmed; firmware remains private',flush=True)
    require(before=={path.relative_to(ROOT).as_posix():sha(path) for path in tracked},'source changed')
    result=dict(result='completed',independent_core=dict(url='https://github.com/jarikomppa/emu8051',
        commit=PIN,license='MIT',modified=False,pin_cycle_exact=False),source_hashes=before,
        compiler_sha256=sha(Path(command[0])),executable_sha256=sha(executable),runs=results,
        counter_initializers=initializers,causal_probes=probes,
        negative_controls=['modified ROM rejected against original profile in each causal probe'],
        hardware_test=False,rtl_changed=False,timing_comparison_claimed=False)
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n')

if __name__=='__main__':main()
