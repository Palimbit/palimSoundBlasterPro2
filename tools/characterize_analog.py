#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Ideal small-signal calculations for two inspected Snark Barker stages."""
import argparse,csv,cmath,json,math,re
from pathlib import Path
from qualify_card import ROOT,sha,require

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'local output');out.mkdir(parents=True,exist_ok=False)
    reference=ROOT/'reference/snark-barker'
    inventory=json.loads((ROOT/'docs/reference-inventory.json').read_text(encoding='utf-8'))
    for item in inventory['files']:require(sha(reference/item['path'])==item['sha256'],'reference intact')
    schematic=(reference/'SnarkBarker.sch').read_text(encoding='utf-8');parts={}
    for block in schematic.split('$Comp\n')[1:]:
        name=re.search(r'^F 0 "([^"]+)"',block,re.M);value=re.search(r'^F 1 "([^"]+)"',block,re.M)
        if name and value:parts[name[1]]=value[1]
    bom={}
    with (reference/'SnarkBarker.csv').open(encoding='utf-8',newline='') as stream:
        for row in csv.DictReader(stream):
            for name in row['Reference(s)'].split(', '):bom[name]=row['Value']
    expected={'R10':'39K','R11':'68K','R12':'470K','C51':'2200p','C35':'330p',
        'R22':'27K','R25':'27K','R28':'15K','R31':'15K','R29':'47K','R30':'47K',
        'R23':'10K','R24':'10K','C49':'1000p','C54':'1000p','U11':'NJM3403A'}
    for name,value in expected.items():require(parts[name]==value and bom[name]==value,'schematic/BOM agree: '+name)
    # R10 input -> node A -> R11 -> follower input/output B.
    # R12 || C35: B to ground. C51: A to follower output.
    # Input is specifically R10's left terminal; preceding R/C network omitted.
    r1,r2,r3,c1,c2=39000,68000,470000,2200e-12,330e-12
    a0=1+(r1+r2)/r3;a1=(r1+r2)*c2+r1*r2*c1/r3;a2=r1*r2*c1*c2
    w0=math.sqrt(a0/a2);q=math.sqrt(a0*a2)/a1
    rows=[]
    for n in range(401):
        hz=10*10**(n/100);s=2j*math.pi*hz
        h=1/(a0+a1*s+a2*s*s)
        # Separate nodal elimination, independent of the polynomial evaluation.
        d=1/r2+1/r3+s*c2;k=1/r2+s*c1
        node_a=(1/r1)/(1/r1+k-k/(r2*d));node_b=node_a/(r2*d)
        require(abs(h-node_b)<1e-12,'polynomial agrees with node equations')
        rows.append([hz,abs(h),20*math.log10(abs(h)),cmath.phase(h)*180/math.pi])
    with (out/'dac-filter.csv').open('w',newline='',encoding='utf-8') as stream:
        writer=csv.writer(stream);writer.writerow(['frequency_hz','magnitude','db_absolute','phase_degrees']);writer.writerows(rows)
    result=dict(result='calculated, not hardware validated',components=expected,
        source_url='https://github.com/schlae/snark-barker/tree/'+inventory['commit'],
        source_hashes={name:sha(reference/name) for name in ['SnarkBarker.sch','SnarkBarker.csv','SnarkBarker.pdf']},
        authored_recipe_sha256=sha(Path(__file__)),
        dac_filter=dict(input='left terminal R10',output='DIGITAL_OUT',assumptions='ideal follower U5A; mute transistor open; no preceding network',
            denominator=[a0,a1,a2],dc_gain=1/a0,natural_frequency_hz=w0/(2*math.pi),Q=q,
            independent_nodal_checks=len(rows),trace_sha256=sha(out/'dac-filter.csv')),
        mixer=dict(assumptions='ideal U11C/U11B virtual ground; voltage at each input resistor; other branches zero',
            dc_gain=dict(DSP=-10000/27000,OPL2=-10000/15000,CMS=-10000/47000),
            pole_hz=1/(2*math.pi*10000*1000e-12),
            excluded='source impedances, current-output DAC/CMS conversion, coupling, volume and power amplifier'),
        rtl_changed=False,board_test=False)
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
