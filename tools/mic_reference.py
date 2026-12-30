#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Selected microphone connectivity facts, read-only schematic/PCB crosschecks."""
import csv,json,re
from qualify_card import ROOT,sha,require
from switched_reference import pcb_pins

def schematic_pins():
    reference=ROOT/'reference/snark-barker';sch=(reference/'SnarkBarker.sch').read_text(encoding='utf-8');lib=(reference/'SnarkBarker-cache.lib').read_text(encoding='utf-8')
    symbols={}
    for block in re.findall(r'^DEF .*?^ENDDEF',lib,re.M|re.S):
        name=block.splitlines()[0].split()[1];alias=re.search(r'^ALIAS (.*)$',block,re.M)
        pins=[line.split() for line in block.splitlines() if line.startswith('X ')]
        for key in [name]+(alias[1].split() if alias else []):symbols[key]=pins
    coords={};parts={};labels={};points=set();physical={}
    for raw in sch.split('$Comp\n')[1:]:
        block=raw.split('$EndComp')[0];symbol,ref=re.search(r'^L (\S+) (\S+)',block,re.M).groups();unit=int(re.search(r'^U (\d+)',block,re.M)[1])
        x,y=map(int,re.search(r'^P (\d+) (\d+)',block,re.M).groups());a,b,c,d=map(int,block.splitlines()[-1].split());value=re.search(r'^F 1 "([^"]+)"',block,re.M)[1];parts[ref]=value
        for pin in symbols[symbol]:
            if int(pin[9]) not in (0,unit):continue
            px,py=int(pin[3]),int(pin[4]);point=(x+a*px+b*py,y+c*px+d*py);key=ref+'.'+pin[2];coords[key]=point;physical.setdefault(key,[]).append(point);points.add(point)
        if ref.startswith('#PWR'):labels.setdefault(value,[]).append((x,y));points.add((x,y))
    wires=[tuple(map(int,m)) for m in re.findall(r'Wire Wire Line\n\s*(\d+) (\d+) (\d+) (\d+)',sch)]
    for x,y,name in re.findall(r'Text Label (\d+) (\d+) [^\n]+\n([^\n]+)',sch):
        point=(int(x),int(y));points.add(point);labels.setdefault(name,[]).append(point)
    for x1,y1,x2,y2 in wires:points.update(((x1,y1),(x2,y2)))
    points.update((int(x),int(y)) for x,y in re.findall(r'Connection ~ (\d+) (\d+)',sch));parent={p:p for p in points}
    def root(p):
        while parent[p]!=p:parent[p]=parent[parent[p]];p=parent[p]
        return p
    def join(a,b):parent[root(a)]=root(b)
    for x1,y1,x2,y2 in wires:
        for x,y in points:
            if min(x1,x2)<=x<=max(x1,x2) and min(y1,y2)<=y<=max(y1,y2) and (x-x1)*(y2-y1)==(y-y1)*(x2-x1):join((x1,y1),(x,y))
    for group in list(labels.values())+list(physical.values()):
        for point in group[1:]:join(group[0],point)
    return {key:root(p) for key,p in coords.items()},parts,{key:root(ps[0]) for key,ps in labels.items()}

def verify():
    reference=ROOT/'reference/snark-barker';inventory=json.loads((ROOT/'docs/reference-inventory.json').read_text(encoding='utf-8'))
    for item in inventory['files']:require(sha(reference/item['path'])==item['sha256'],'reference intact')
    pins,parts,labels=schematic_pins();pcb=pcb_pins()
    groups=[['MIC1.1','C30.2'],['C30.1','R7.1'],['R7.2','R6.1','C31.2'],['R6.2','R5.1','C32.2','U5.5'],
        ['U5.6','U5.7','C31.1','R8.2'],['R8.1','C38.2','T2.3'],['C38.1','R9.2','C41.2','U5.13'],
        ['R9.1','C41.1','U5.14','U6.2','C40.1'],['C40.2','R15.2','R16.2'],['R15.1','D1.1'],['R16.1','D2.2'],
        ['D2.1','C39.1','R17.2'],['R17.1','T2.2'],['R14.2','R13.1','C89.1','U5.12'],
        ['MIC1.3','R5.2','C32.1','T2.1','D1.2','C39.2','R13.2','C89.2'],['U6.3','U5.8','R18.2'],['U6.1','R26.2','U13.26']]
    for group in groups:
        require(len({pins[k] for k in group})==1,'mic schematic connection '+str(group))
        require(len({pcb[k] for k in group})==1,'mic PCB connection '+str(group))
    require(len({pins[g[0]] for g in groups})==len(groups) and len({pcb[g[0]] for g in groups})==len(groups),'distinct mic nets')
    require(pins['R14.1']==labels['+5VD'] and pins['R13.2']==labels['GNDA'],'bias supply and ground')
    require(pins['R_BODGE1.1']==pins['U5.4']==labels['+5VA'] and pins['R_BODGE1.2']==pins['U5.14'],'documented bodge on op-amp pins 4 and 14')
    require('R_BODGE1.1' not in pcb and 'R_BODGE1.2' not in pcb,'bodge has no PCB footprint')
    expected={'R5':'470K','R6':'68K','R7':'68K','R8':'10K','R9':'470K','R13':'39.0K 1%','R14':'100.0K 1%','R15':'470','R16':'470','R17':'33K',
        'C30':'10uF 16V','C31':'1000p','C32':'330p','C38':'10uF 16V','C39':'10uF 16V','C40':'100uF 16V','C41':'47p','C89':'0.1u','T2':'2N3904','D1':'1N4148','D2':'1N4148','R_BODGE1':'4.7K','U5':'LM324','U6':'LM393'}
    with (reference/'SnarkBarker.csv').open(encoding='utf-8',newline='') as f:bom={ref:r['Value'] for r in csv.DictReader(f) for ref in r['Reference(s)'].split(', ')}
    for key,value in expected.items():require(parts[key]==bom[key]==value,'mic schematic/BOM '+key)
    return dict(components=expected,schematic_and_pcb_groups_checked=len(groups),bodge='schematic and README U5 pins 4..14, no PCB footprint',
        reference_commit=inventory['commit'],reference_intact=True,source_hashes={n:sha(reference/n) for n in ('SnarkBarker.sch','SnarkBarker-cache.lib','SnarkBarker.kicad_pcb','SnarkBarker.csv','README.md')})

if __name__=='__main__':
    pins,parts,labels=schematic_pins();pcb=pcb_pins()
    selected=['MIC1','R5','R6','R7','R8','R9','R13','R14','R15','R16','R17','C30','C31','C32','C38','C39','C40','C41','C89','T2','D1','D2','R_BODGE1']
    for ref in selected:
        print(ref,parts[ref],[(k,p,[n for n,r in labels.items() if r==p],pcb.get(k)) for k,p in pins.items() if k.startswith(ref+'.')])
