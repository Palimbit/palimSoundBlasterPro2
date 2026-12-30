#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Private one-JT8051 production tests; no ROM bytes in published sources."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import zlib
from firmware_identity import load_hex
from qualify_card import ROOT, sha, require
from qualify_audio_economy import compile_test, environment, run


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--creative', type=Path, default=ROOT/'work/firmware-compare/sbv202.hex')
    p.add_argument('--anchor', type=Path, default=ROOT/'reference/snark-barker/firmware/sb.hex')
    p.add_argument('--negative-controls', action='store_true')
    p.add_argument('--intel-ram', action='store_true')
    p.add_argument('--device-family', choices=['Cyclone V','Cyclone IV E'], default='Cyclone V')
    a=p.parse_args()
    out=a.output.resolve()
    require(out.is_relative_to(ROOT/'build'), 'output under build/')
    out.mkdir(parents=True,exist_ok=False)
    deps=ROOT/'build/mcu-deps'
    manifest=json.loads((deps/'manifest.json').read_text())
    require(manifest['commit']=='f64dbe2fd4a93df954d74248bf65b4abe8d97a57' and not manifest['core_modified'], 'pinned JT8051')
    for name,digest in manifest['sources'].items():require(sha(ROOT/'reference/jtcores'/name)==digest,'JT8051 '+name)
    for name,digest in manifest['generated'].items():require(sha(deps/name)==digest,'generated '+name)
    provenance=json.loads((ROOT/'docs/firmware-provenance.json').read_text())
    images={}
    firmware_hashes={}
    for name,path in [('creative',a.creative),('anchor',a.anchor)]:
        image=load_hex(path)
        data=bytes(image.get(i,255) for i in range(4096))
        require(hashlib.sha256(data).hexdigest()==provenance['firmware'][name]['sha256_image_4k_ff'],'firmware identity '+name)
        images[name]=data;firmware_hashes[name]=sha(path)
    sources=sorted((ROOT/'reference/jtcores/modules/jt8051/hdl').glob('*.v'))+[
        ROOT/name for name in ('rtl/card/sb_card_production.sv','rtl/card/sb_card_mcu.sv',
            'rtl/card/sb_card_bridge.sv','rtl/card/sb_gameport.sv','rtl/mcu/sb_mcu_iram.sv',
            'rtl/mcu/sb_firmware_store.sv','tests/sb_card_production_tb.sv')]+sorted((ROOT/'rtl/analog').glob('*.sv'))
    tracked=sources+sorted((ROOT/'rtl/analog').glob('*.svh'))+[Path(__file__),
        ROOT/'tools/qualify_audio_economy.py',ROOT/'tools/firmware_identity.py',
        ROOT/'tools/build_cleanup.py',ROOT/'tools/qualify_card.py',ROOT/'tools/low_disk_make.mk',
        ROOT/'docs/firmware-provenance.json']
    before={f.relative_to(ROOT).as_posix():sha(f) for f in tracked}
    (out/'inputs.json').write_text(json.dumps(dict(source_hashes=before,
        jt8051=manifest,firmware_file_hashes=firmware_hashes),indent=2)+'\n')
    env=environment()
    crc=[f'+CRC{i}={zlib.crc32(images[name]):08x}' for i,name in enumerate(('creative','anchor'))]
    def inputs(folder):
        folder.mkdir(parents=True,exist_ok=True)
        for name in manifest['generated']:shutil.copy2(deps/name,folder/name)
        for name,data in images.items():(folder/f'{name}.mem').write_text(''.join(f'{b:02x}\n' for b in data))
    runs=[];negatives=[]
    library=Path('C:/intelFPGA_lite/21.1/quartus/eda/sim_lib/altera_mf.v')
    library_hash=sha(library) if a.intel_ram else None
    cases=((1,2,50000000),) if a.intel_ram else ((1,2,50000000),(1,1,50000000),(0,2,50000000))
    for economy,banks,clock in cases:
        folder=out/f'economy-{economy}-banks-{banks}-{clock}'
        inputs(folder)
        if a.intel_ram:
            run([ROOT/'work/icarus/ucrt64/bin/iverilog.exe','-g2012','-DSIMULATION',
                '-s','sb_card_production_tb','-I'+folder.as_posix(),'-I'+(ROOT/'rtl/analog').as_posix(),
                '-Psb_card_production_tb.INTEL_RAM=1',
                f'-Psb_card_production_tb.DEVICE_FAMILY="{a.device_family}"',
                '-o','test.vvp']+sources+[library],folder,'compile.log',env)
            execute=[ROOT/'work/icarus/ucrt64/bin/vvp.exe','test.vvp']
        else:
            executable=compile_test('sb_card_production_tb',folder/'compile',sources,env,
                [f'-GECONOMY={economy}',f'-GBANKS={banks}',f'-GCLOCK_HZ={clock}'],
                [folder,ROOT/'rtl/analog'],['-DSIMULATION'])
            execute=[executable]
        log=run(execute+crc,folder,'simulation.log',env)
        require('PASS PRODUCTION' in log,'production completion')
        summary=next(line for line in log.splitlines() if line.startswith('PASS PRODUCTION'))
        print(summary,flush=True)
        runs.append(dict(economy=economy,banks=banks,clock_hz=clock,result='pass',summary=summary))
    if a.negative_controls and not a.intel_ram:
        for name,source,old,new,expected in (
            ('live-menu',ROOT/'rtl/card/sb_card_production.sv','else if(cold_reset)begin','else begin','gameport menu is cold only'),
            ('capture-direction',ROOT/'rtl/card/sb_card_bridge.sv','wire dma_input=dma_transfer && !dma_from_device;',
             'wire dma_input=dma_transfer;','capture never injects playback commands')):
            folder=out/('negative-'+name);inputs(folder)
            require(source.read_text().count(old)==1,'unique mutation '+name)
            mutant=folder/'mutant.sv';mutant.write_text(source.read_text().replace(old,new))
            executable=compile_test('sb_card_production_tb',folder/'compile',
                [mutant if f==source else f for f in sources],env,(),[folder,ROOT/'rtl/analog'],['-DSIMULATION'])
            run([executable]+crc,folder,'simulation.log',env,expected)
            negatives.append(dict(name=name,result='rejected',mutant_sha256=sha(mutant)))
    require(before=={f.relative_to(ROOT).as_posix():sha(f) for f in tracked},'sources unchanged')
    if a.intel_ram:require(sha(library)==library_hash,'external model unchanged')
    (out/'result.json').write_text(json.dumps(dict(result='pass',source_hashes=before,
        jt8051=manifest,firmware_file_hashes=firmware_hashes,runs=runs,negative_controls=negatives,
        external_synthesizers='OPL/CMS bus and Q28 sample interfaces; no engines instantiated',
        firmware_bytes_distributed=False,platform_integrated=False,board_test=False,
        intel_ram=a.intel_ram,device_family=a.device_family if a.intel_ram else None,
        external_model_sha256=library_hash,qualified_production_clock_hz=50000000),indent=2)+'\n')


if __name__=='__main__':main()
