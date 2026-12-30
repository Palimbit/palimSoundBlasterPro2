#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Prepare a separately identified SAA1099 derivative; original stays intact."""
import argparse,json
from pathlib import Path
from qualify_card import ROOT,sha,require

def prepare(folder):
    folder=Path(folder).resolve();require(folder.is_relative_to(ROOT/'build'),'derivative under build')
    folder.mkdir(parents=True,exist_ok=False)
    manifest=json.loads((ROOT/'docs/cms-dependency.json').read_text())
    original=ROOT/'reference/saa1099/saa1099.sv'
    require(sha(original)==manifest['files']['saa1099.sv'],'pinned original hash')
    data=original.read_bytes();old=b"phases[8] = '{0,0,0,0,1,1,0,0};";new=b"phases[8] = '{0,0,0,0,1,1,1,0};"
    require(data.count(old)==1,'single phase-table patch site')
    target=folder/'saa1099.sv';target.write_bytes(data.replace(old,new))
    result=dict(original=manifest,original_source_sha256=sha(original),corrected_source_sha256=sha(target),
        change='phases[6] 0 -> 1: single attack reaches its terminal zero phase',
        source_notice='Sorgelig 2016-2019, based on Miguel Angel Rodriguez Jodar and Dave Hooper; original notices preserved',
        license='GPL-2.0-or-later derivative; GPL-3.0-or-later composition',
        specification='Philips/Mullard SAA1099 August1984 pp13-15 Fig5g',
        original_reference_unchanged=sha(original)==manifest['files']['saa1099.sv'],
        recipe_sha256=sha(Path(__file__)))
    (folder/'correction.json').write_text(json.dumps(result,indent=2)+'\n')
    return target,result

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();target,result=prepare(a.output);print(target);print(json.dumps(result))
