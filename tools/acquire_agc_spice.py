#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Acquire pinned local-only SPICE tools/models; nothing from work/ is released."""
import argparse,hashlib,json,subprocess,urllib.request,zipfile
from pathlib import Path
from qualify_card import ROOT,require,sha

DOWNLOADS={
 'ngspice-47_64.7z':('https://downloads.sourceforge.net/project/ngspice/ng-spice-rework/47/ngspice-47_64.7z','59225971bd68cdd1199443649aa4615a9e6d684933f205ab49006a3942518f5a'),
 '2n3904.zip':('https://diotec.com/request/spice/2n3904.zip','81ab08bad728ad12c2cb080d78debb7dd8b7cbf3a2e79832285966b7e93c38ba'),
 '1n4148.zip':('https://diotec.com/request/spice/1n4148.zip','67f0c4a5738f7a425f9099b56a3f4c045cfc7b0e80f6ca81e9ac8a3afe6d238e')}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--sevenzip',type=Path,default=Path('C:/Program Files/7-Zip/7z.exe'));a=p.parse_args()
    out=ROOT/'work/agc-research';out.mkdir(parents=True,exist_ok=True);records={}
    for name,(url,digest) in DOWNLOADS.items():
        path=out/name
        if not path.exists():
            data=urllib.request.urlopen(url,timeout=60).read();require(hashlib.sha256(data).hexdigest()==digest,'download identity '+name);path.write_bytes(data)
        require(sha(path)==digest,'local archive identity '+name);records[name]=dict(url=url,sha256=digest,bytes=path.stat().st_size)
        if name.endswith('.zip'):
            part=name[:-4];member=part+'_spice.lib';dest=out/(part+'-'+member)
            with zipfile.ZipFile(path) as z:
                require(member in z.namelist(),'expected local vendor member');data=z.read(member)
            if not dest.exists():dest.write_bytes(data)
            require(dest.read_bytes()==data,'unmodified vendor member');records[dest.name]=dict(archive=name,member=member,sha256=sha(dest),redistribute=False)
    engine=out/'ngspice/Spice64/bin/ngspice_con.exe'
    if not engine.exists():
        archive=out/'ngspice-47_64.7z';listing=subprocess.run([str(a.sevenzip),'l','-slt',str(archive)],capture_output=True,text=True,check=True).stdout
        members=[line[7:] for line in listing.split('----------\n')[-1].splitlines() if line.startswith('Path = ')]
        require(members and all(v.replace('\\','/').startswith('Spice64') and '..' not in Path(v).parts and not Path(v).is_absolute() for v in members),'confined SPICE archive members')
        subprocess.run([str(a.sevenzip),'x',str(archive),'-o'+str(out/'ngspice'),'-y'],check=True,capture_output=True)
    require(sha(engine)=='22d5cae2bd32b2e39157a8d27bf457122f68285b72a9ebefdf41551b628233ab','pinned SPICE executable')
    records['runtime']={p.relative_to(out).as_posix():sha(p) for p in list(engine.parent.glob('*.dll'))+[engine,out/'ngspice/Spice64/share/ngspice/scripts/spinit']}
    (out/'acquisition.json').write_text(json.dumps(dict(records=records,source_sha256=sha(Path(__file__)),vendor_rights='Local simulation only; no redistribution permission assumed. Vendor files and executables excluded from delivery.'),indent=2)+'\n',encoding='utf-8')
    print('PASS pinned SPICE acquisition')
if __name__=='__main__':main()
