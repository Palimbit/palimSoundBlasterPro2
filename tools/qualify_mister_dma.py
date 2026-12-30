#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the actual PCS86/KF8237 DMA controller against the sound integration."""
import argparse
import json
from pathlib import Path
import shutil
from qualify_card import ROOT,sha,require
from qualify_audio_economy import compile_test,environment,run


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--native-evidence',type=Path,required=True)
    p.add_argument('--stage',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();out=a.output.resolve();native=a.native_evidence.resolve();stage=a.stage.resolve()
    require(out.is_relative_to(ROOT/'build') and native.is_relative_to(ROOT/'build'),'local output/evidence')
    out.mkdir(parents=True,exist_ok=False)
    metadata=json.loads((stage/'snark-stage.json').read_text());stable=Path(metadata['stable_stage'])
    prior=json.loads((native/'result.json').read_text());inputs=json.loads((native/'inputs.json').read_text())
    require(prior['result']=='pass','native qualification passed')
    for name,digest in inputs['source_hashes'].items():require(sha(Path(name))==digest,'unchanged native source '+name)
    for name,digest in metadata['baseline_source_hashes'].items():require(sha(stable/name)==digest,'unchanged stable source '+name)
    sources=[Path(name) for name in inputs['source_hashes'] if Path(name).suffix in ('.sv','.v') and Path(name).parent.name!='tests']
    # Keep the package first, independently of dictionary order in the evidence.
    sources.sort(key=lambda path:(path.name!='opl2_pkg.sv',str(path)))
    sources+=[stable/'pcs86_dma_xta_byte.v']+sorted((stable/'kf8237').glob('*.sv'))+[ROOT/'tests/sb_mister_dma_tb.sv']
    tracked=sources+[Path(name) for name in inputs['source_hashes'] if Path(name).suffix=='.svh']+list((stable/'kf8237').glob('*.svh'))+[Path(__file__),ROOT/'tools/qualify_audio_economy.py',ROOT/'tools/low_disk_make.mk']
    before={str(path):sha(path) for path in tracked}
    for filename in ('creative.mem','anchor.mem','jt8051.uc','jt8051.vh','jt8051_param.vh'):
        shutil.copy2(native/'native'/filename,out/filename)
    env=environment()
    (out/'inputs.json').write_text(json.dumps(dict(source_hashes=before,native_receipt_sha256=sha(native/'result.json')),indent=2)+'\n')
    executable=compile_test('sb_mister_dma_tb',out/'compile',sources,env,(),[out,ROOT/'rtl/analog',stable/'kf8237'],['-DSIMULATION'])
    log=run([executable],out,'simulation.log',env)
    require('PASS MISTER DMA' in log,'DMA completion')
    summary=next(line for line in log.splitlines() if line.startswith('PASS MISTER DMA'));print(summary,flush=True)
    require(before=={str(path):sha(path) for path in tracked},'sources unchanged')
    (out/'result.json').write_text(json.dumps(dict(result='pass',source_hashes={Path(name).relative_to(ROOT).as_posix():digest for name,digest in before.items() if Path(name).is_relative_to(ROOT)},
        external_sources={name:digest for name,digest in before.items() if not Path(name).is_relative_to(ROOT)},
        native_receipt_sha256=sha(native/'result.json'),summary=summary,real_controller='PCS86 pcs86_dma_xta_byte + existing Kitune-san KF8237',
        scope='DMA1, 16-byte playback/capture blocks for both real firmwares, memory backend model; CPU/PIC/whole-machine simulation excluded',
        board_test=False,firmware_distributed=False),indent=2)+'\n')


if __name__=='__main__':main()
