#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only checks of selected pins/nets; no third-party netlist is emitted."""
import csv,json,re
from qualify_card import ROOT,sha,require

def verify():
    reference=ROOT/'reference/snark-barker';inventory=json.loads((ROOT/'docs/reference-inventory.json').read_text(encoding='utf-8'))
    for item in inventory['files']:require(sha(reference/item['path'])==item['sha256'],'reference intact')
    sch=(reference/'SnarkBarker.sch').read_text(encoding='utf-8');lib=(reference/'SnarkBarker-cache.lib').read_text(encoding='utf-8')
    symbols={}
    for block in re.findall(r'^DEF .*?^ENDDEF',lib,re.M|re.S):
        name=block.splitlines()[0].split()[1];alias=re.search(r'^ALIAS (.*)$',block,re.M)
        pins=[line.split() for line in block.splitlines() if line.startswith('X ')]
        for key in [name]+(alias[1].split() if alias else []):symbols[key]=pins
    coords={};parts={};power={};points=set()
    for block in sch.split('$Comp\n')[1:]:
        block=block.split('$EndComp')[0];symbol,ref=re.search(r'^L (\S+) (\S+)',block,re.M).groups()
        unit=int(re.search(r'^U (\d+)',block,re.M)[1]);x,y=map(int,re.search(r'^P (\d+) (\d+)',block,re.M).groups())
        transform=list(map(int,block.splitlines()[-1].split()));a,b,c,d=transform
        value=re.search(r'^F 1 "([^"]+)"',block,re.M)[1];parts[ref]=value
        require(symbol in symbols,'cached symbol '+symbol)
        for pin in symbols[symbol]:
            if int(pin[9]) not in (0,unit):continue
            px,py=int(pin[3]),int(pin[4]);point=(x+a*px+b*py,y+c*px+d*py)
            coords[ref+'.'+pin[2]]=point;points.add(point)
        if symbol in ('GNDA','GND','+5VD'):power.setdefault(symbol,[]).append((x,y));points.add((x,y))
    wires=[tuple(map(int,m)) for m in re.findall(r'Wire Wire Line\n\s*(\d+) (\d+) (\d+) (\d+)',sch)]
    labels={}
    for x,y,name in re.findall(r'Text Label (\d+) (\d+) [^\n]+\n([^\n]+)',sch):
        point=(int(x),int(y));points.add(point);labels.setdefault(name,[]).append(point)
    for x1,y1,x2,y2 in wires:points.update([(x1,y1),(x2,y2)])
    parent={p:p for p in points}
    def root(p):
        while parent[p]!=p:parent[p]=parent[parent[p]];p=parent[p]
        return p
    def join(a,b):parent[root(a)]=root(b)
    for x1,y1,x2,y2 in wires:
        for x,y in points:
            if min(x1,x2)<=x<=max(x1,x2) and min(y1,y2)<=y<=max(y1,y2) and (x-x1)*(y2-y1)==(y-y1)*(x2-x1):join((x1,y1),(x,y))
    for group in list(power.values())+list(labels.values()):
        for point in group[1:]:join(group[0],point)
    groups=[['U12.14','R38.1'],['U12.4','U5.9','R18.1'],['U5.8','R18.2','R10.2'],
        ['R10.1','R11.2','C51.2','T1.3'],['R11.1','R12.1','C35.1','U5.3'],
        ['U5.1','U5.2','C51.1','R25.2','R22.2'],['R12.2','C35.2','U5.10','U11.5','U11.10'],
        ['R25.1','U11.9','R24.2','C54.1'],['U11.8','R24.1','C54.2'],
        ['R22.1','U11.6','R23.2','C49.2'],['U11.7','R23.1','C49.1']]
    for group in groups:require(len({root(coords[key]) for key in group})==1,'selected connectivity '+str({key:(coords[key],root(coords[key])) for key in group}))
    require(root(coords['R38.2'])==root(power['+5VD'][0]),'DAC reference +5VD')
    require(root(coords['R12.2'])==root(power['GNDA'][0]),'filter analog ground')
    require(len({root(coords[group[0]]) for group in groups})==len(groups),'selected distinct nets')
    expected={'R38':'2.70K 1%','R18':'1.5K 1%','R10':'39K','R11':'68K','R12':'470K','C51':'2200p','C35':'330p',
        'R22':'27K','R25':'27K','R23':'10K','R24':'10K','C49':'1000p','C54':'1000p','U5':'LM324','U11':'NJM3403A'}
    bom={}
    with (reference/'SnarkBarker.csv').open(encoding='utf-8',newline='') as stream:
        for row in csv.DictReader(stream):
            for name in row['Reference(s)'].split(', '):bom[name]=row['Value']
    for key,value in expected.items():require(parts[key]==value and bom[key]==value,'BOM and schematic '+key)
    return dict(result='pass',connected_groups_checked=len(groups),reference_rails_checked=2,distinct_nets_checked=len(groups),
        components=expected,reference_commit=inventory['commit'],reference_intact=True,
        source_hashes={name:sha(reference/name) for name in ['SnarkBarker.sch','SnarkBarker-cache.lib','SnarkBarker.csv']},
        recipe_sha256=sha(ROOT/'tools/dac_topology.py'),scope='selected DAC/filter/DSP mixer branch; not a complete electrical design audit')

if __name__=='__main__':print(json.dumps(verify(),indent=2))
