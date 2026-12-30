#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Create private 4096-byte BIN inputs for the MiSTer F1/F2 file selectors."""
import argparse
import hashlib
import json
from pathlib import Path
import zlib
from firmware_identity import load_hex
from qualify_card import ROOT, require, sha


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--creative',type=Path,default=ROOT/'work/firmware-compare/sbv202.hex')
    p.add_argument('--anchor',type=Path,default=ROOT/'reference/snark-barker/firmware/sb.hex')
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();out=a.output.resolve()
    require(out.is_relative_to(ROOT/'build'),'private output under build/')
    require(not out.exists(),'fresh output required');out.mkdir(parents=True)
    pins=json.loads((ROOT/'docs/firmware-provenance.json').read_text())
    results=[]
    for name,path,filename,index in (('creative',a.creative,'creative202.bin',1),('anchor',a.anchor,'anchor201.bin',2)):
        image=load_hex(path);require(all(0<=address<4096 for address in image),'4 KiB address range')
        data=bytes(image.get(address,255) for address in range(4096));digest=hashlib.sha256(data).hexdigest()
        require(digest==pins['firmware'][name]['sha256_image_4k_ff'],'identified firmware '+name)
        (out/filename).write_bytes(data)
        results.append(dict(profile=name,file=filename,ioctl_file_number=index,bytes=len(data),sha256=digest,
                            crc32=f'{zlib.crc32(data):08x}',source_hex_sha256=sha(path)))
    (out/'private-inputs.json').write_text(json.dumps(dict(local_only=True,do_not_commit_or_publish=True,images=results),indent=2)+'\n')
    print('Prepared private MiSTer inputs:',', '.join(result['file'] for result in results))


if __name__=='__main__':main()
