#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Private MiSTer HPS/CDC/OPL/DMA tests against identified existing core sources."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
from firmware_identity import load_hex
from qualify_card import ROOT, sha, require
from qualify_audio_economy import compile_test, environment, run


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--stage',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--negative-controls',action='store_true')
    a=p.parse_args();stage=a.stage.resolve();out=a.output.resolve()
    require(out.is_relative_to(ROOT/'build') and stage.is_relative_to(ROOT/'build'),'local stages')
    out.mkdir(parents=True,exist_ok=False)
    manifest=json.loads((stage/'snark-stage.json').read_text());stable=Path(manifest['stable_stage'])
    for name,digest in manifest['baseline_source_hashes'].items():require(sha(stable/name)==digest,'stable '+name)
    jt=manifest['jt8051'];deps=ROOT/'build/mcu-deps'
    for name,digest in jt['sources'].items():require(sha(ROOT/'reference/jtcores'/name)==digest,'JT '+name)
    for name,digest in jt['generated'].items():require(sha(deps/name)==digest,'JT generated '+name)
    cms=json.loads((ROOT/'docs/cms-dependency.json').read_text())
    for name,digest in cms['files'].items():require(sha(ROOT/'reference/saa1099'/name)==digest,'CMS '+name)
    sources=[ROOT/'reference/jtcores'/name for name in jt['sources'] if Path(name).suffix=='.v' and Path(name).parent.name=='hdl']
    sources+=[stable/'opl2/opl2_pkg.sv']+[stable/name for name in manifest['OPL_sources_read_only'] if name!='opl2/opl2_pkg.sv' and Path(name).suffix=='.sv']
    sources+=[stable/name for name in ('cpu_pcs86_adlib_byte.sv','pcs86_adlib_timers.sv','pcs86_audio_mix.sv')]
    sources+=[ROOT/'reference/saa1099/saa1099.sv']
    sources+=[ROOT/'rtl/card'/name for name in ('sb_card_production.sv','sb_card_mcu.sv','sb_card_bridge.sv','sb_gameport.sv','sb_cms_pair.sv')]
    sources+=[ROOT/'rtl/mcu'/name for name in ('sb_firmware_store.sv','sb_mcu_iram.sv')]+[ROOT/'rtl/opl/sb_opl_request_bridge.sv']
    sources+=sorted((ROOT/'rtl/analog').glob('*.sv'))+sorted((ROOT/'rtl/mister').glob('*.sv'))+[ROOT/'tests/sb_mister_tb.sv']
    audio_implementation=manifest.get('audio_implementation','compact')
    wrapper=ROOT/'rtl/mister/sb_mister_pcs86.sv'
    if audio_implementation!='compact':
        variant=stage/f'sb_mister_pcs86_{audio_implementation}.sv'
        require(sha(variant)==manifest['source_manifest'][variant.name],'identified reference wrapper')
        sources=[variant if path==wrapper else path for path in sources]
        wrapper=variant
    tracked=sources+sorted((ROOT/'rtl/analog').glob('*.svh'))+[Path(__file__),ROOT/'tests/sb_mister_unit_tb.sv',
        ROOT/'tools/qualify_audio_economy.py',ROOT/'tools/firmware_identity.py',ROOT/'tools/build_cleanup.py',ROOT/'tools/low_disk_make.mk']
    before={str(path):sha(path) for path in tracked}
    env=environment()
    pins=json.loads((ROOT/'docs/firmware-provenance.json').read_text());images={};firmware_hashes={}
    for name,path in [('creative',ROOT/'work/firmware-compare/sbv202.hex'),('anchor',ROOT/'reference/snark-barker/firmware/sb.hex')]:
        decoded=load_hex(path);data=bytes(decoded.get(i,255) for i in range(4096))
        require(hashlib.sha256(data).hexdigest()==pins['firmware'][name]['sha256_image_4k_ff'],'private firmware '+name)
        images[name]=data;firmware_hashes[name]=sha(path)
    (out/'inputs.json').write_text(json.dumps(dict(source_hashes=before,firmware_file_hashes=firmware_hashes,stage_manifest_sha256=sha(stage/'snark-stage.json')),indent=2)+'\n')
    unit=out/'unit';unit.mkdir()
    unit_sources=[ROOT/'rtl/mister/sb_cdc_request.sv',ROOT/'rtl/mister/sb_cms_scale.sv',ROOT/'tests/sb_mister_unit_tb.sv']
    run([ROOT/'work/icarus/ucrt64/bin/iverilog.exe','-g2012','-s','sb_mister_unit_tb','-o','unit.vvp']+unit_sources,unit,'compile.log',env)
    log=run([ROOT/'work/icarus/ucrt64/bin/vvp.exe','unit.vvp'],unit,'simulation.log',env)
    require('PASS MISTER UNIT' in log,'unit completion');print(log.strip(),flush=True)
    def inputs(folder):
        folder.mkdir(parents=True,exist_ok=True)
        for name in jt['generated']:shutil.copy2(deps/name,folder/name)
        for name,data in images.items():(folder/f'{name}.mem').write_text(''.join(f'{b:02x}\n' for b in data))
    folder=out/'native';inputs(folder)
    execute=compile_test('sb_mister_tb',folder/'compile',sources,env,(),[folder,ROOT/'rtl/analog'],['-DSIMULATION'])
    log=run([execute],folder,'simulation.log',env)
    require('PASS MISTER ' in log,'native completion')
    summary=next(line for line in log.splitlines() if line.startswith('PASS MISTER '));print(summary,flush=True)
    negatives=[]
    if a.negative_controls:
        source=wrapper
        for name,old,new,expected in (
            ('wrong-crc',".load_expected_crc32(load_bank?32'h82ca456b:32'h001ad348)",".load_expected_crc32(32'd0)",'ioctl commit validates complete image'),
            ('linked-volumes','.speaker_volume(speaker_volume),.adlib_pcm', '.speaker_volume(card_volume),.adlib_pcm','PC Speaker independent of card volume'),
            ('duplicate-attenuation','COMPACT_PCM!=0 ? held_left :', 'COMPACT_PCM!=0 ? (held_left>>>card_volume) :','no duplicate PCM attenuation'),
            ('volume-stuck-muted','volume_sync<=volume_meta;',"volume_sync<=2'd3;",'card audio survives speaker mute')):
            if audio_implementation!='compact' and name in ('duplicate-attenuation','volume-stuck-muted'):
                continue
            folder=out/('negative-'+name);inputs(folder)
            require(source.read_text().count(old)==1,'unique mutant '+name)
            mutant=folder/'mutant.sv';mutant.write_text(source.read_text().replace(old,new))
            execute=compile_test('sb_mister_tb',folder/'compile',[mutant if path==source else path for path in sources],
                env,(),[folder,ROOT/'rtl/analog'],['-DSIMULATION'])
            run([execute],folder,'simulation.log',env,expected)
            negatives.append(dict(name=name,result='rejected',sha256=sha(mutant)))
    require(before=={str(path):sha(path) for path in tracked},'sources unchanged')
    require(sha(stable/'output_files/PCS86Post.rbf')==manifest['stable_rbf_sha256'],'stable bitstream unchanged')
    local={Path(name).relative_to(ROOT).as_posix():digest for name,digest in before.items() if Path(name).is_relative_to(ROOT)}
    external={name:digest for name,digest in before.items() if not Path(name).is_relative_to(ROOT)}
    (out/'result.json').write_text(json.dumps(dict(result='pass',source_hashes=local,external_sources=external,
        stable_rbf_sha256=manifest['stable_rbf_sha256'],firmware_file_hashes=firmware_hashes,
        unit='1200 CDC responses, cancelled request and all 511 CMS sums',native_summary=summary,
        negative_controls=negatives,host_sd_transport='MiSTer HPS ioctl strobe/flow-control interface exercised; no physical SD test',
        board_test=False,full_machine_simulation=False,firmware_distributed=False),indent=2)+'\n')


if __name__=='__main__':main()
