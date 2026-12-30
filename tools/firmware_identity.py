#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Static comparison of local Intel HEX images; never executes firmware."""
import argparse, hashlib, json
from pathlib import Path

def load_hex(path):
    image={}; eof=False
    for line in path.read_text().splitlines():
        assert line.startswith(':')
        record=bytes.fromhex(line[1:])
        assert len(record)==record[0]+5 and sum(record)%256==0
        address=int.from_bytes(record[1:3],'big')
        if record[3]==0:
            for offset,value in enumerate(record[4:-1]):
                assert address+offset not in image
                image[address+offset]=value
        else:
            assert record[3]==1 and record[0]==0
            eof=True
    assert eof and max(image)<4096
    return image

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('images',type=Path,nargs='+')
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();images=[load_hex(x) for x in a.images]
    canonical=[bytes(x.get(i,255) for i in range(4096)) for x in images]
    result=dict(fill_for_unpopulated_addresses='FF', firmware_executed=False,
        images=[dict(path=x.as_posix(),populated_bytes=len(m),
             sha256_4k=hashlib.sha256(c).hexdigest()) for x,m,c in zip(a.images,images,canonical)],
        comparisons=[dict(other=a.images[i].as_posix(),
          different_bytes=sum(x!=y for x,y in zip(canonical[0],canonical[i])),
          equal_at_all_reference_addresses=all(images[i].get(addr)==value for addr,value in images[0].items()))
          for i in range(1,len(images))])
    a.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))
