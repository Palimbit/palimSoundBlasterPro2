#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Deliver identified OPL branch, tagged join, isolated synthesis and limits."""
import json,os,re,shutil,sys,zipfile
from pathlib import Path
from qualify_card import ROOT,sha,require
from opl_context import inspect_context
from qualify_audio_aperture import rows

def read(p):return json.loads(p.read_text(encoding='utf-8'))
def check(d):
    for name,digest in d.get('source_hashes',d.get('sources',{})).items():require(sha(ROOT/name)==digest,'source '+name)

def plot(positive,path):
    os.environ['MPLCONFIGDIR']=str(ROOT/'work/opl-alignment-matplotlib');sys.path.insert(0,str(ROOT/'work/plot-deps'))
    import numpy as np
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,(err,time)=plt.subplots(2,1,figsize=(11,8),layout='constrained');x=np.arange(4)
    for key,offset,label,color in (('continuous_max_error_volts',-.17,'Máximo','#3b78a2'),('continuous_rms_error_volts',.17,'RMS','#218d78')):
        values=[r['analysis'][key]*1e6 for r in positive];err.bar(x+offset,values,.3,label=label,color=color)
        for i,value in enumerate(values):err.text(i+offset,value+.4,f'{value:.2f}',ha='center',fontsize=9)
    err.set(xticks=x,xticklabels=[f'{r["clock_hz"]/1e6:g} MHz / {r["rate"]//1000} kHz' for r in positive],
        ylim=(0,62),ylabel='Error OPL (µV equivalentes de ensayo)',title='OPL: RTL frente a la misma red continua siguiendo cada transición')
    err.legend();err.grid(axis='y',alpha=.2)
    folder=ROOT/'build/opl-alignment-qualified/50000000-384000';b=rows(folder/'branches.csv')[:39];s=rows(folder/'sum.csv')[:39]
    ends=[((i+1)*50000000+384000-1)//384000 for i in range(39)]
    time.plot(x:=np.arange(39),[r['cycle']-e for r,e in zip(b,ends)],label='OPL y CMS: publicación',color='#3b78a2',marker='.',lw=1)
    arrival=[r['cycle']-e-1 for r,e in zip(s,ends)]
    time.plot(x,arrival,label='DSP sintético: llegada',color='#8b799e',marker='.',lw=1)
    time.plot(x,[r['cycle']-e for r,e in zip(s,ends)],label='Suma: mismo índice de muestra',color='#218d78',marker='.',lw=1)
    time.set(xlabel='Índice de muestra',ylabel='Ciclos desde el cierre representado',ylim=(20,59),title='La demora de publicación no cambia el instante representado · 50 MHz / 384 kHz')
    time.grid(alpha=.2);time.legend(ncol=1,fontsize=9,loc='lower right')
    fig.suptitle('OPL2 y CMS alineados · DSP de prueba con latencia variable',fontsize=15)
    fig.supxlabel('Escalas de ingeniería sin calibración física. Ensayos finitos; la cadena DAC DSP real todavía no participa.',fontsize=10)
    fig.savefig(path,dpi=150);plt.close(fig)

def main():
    folder=ROOT/'build/opl-alignment-qualified';result=read(folder/'result.json');check(result)
    require(result['result']=='pass' and result['source_hashes']==read(folder/'inputs.json')['source_hashes'],'pre-compilation identities')
    require(not any(result[k] for k in ('integrated_in_card','board_test','firmware_used')),'isolated scope')
    _,external=inspect_context()
    require(external==result['external_context'],'external read-only identities')
    positive=[r for r in result['runs'] if r['result']=='pass'];negative=[r for r in result['runs'] if r['result']=='rejected']
    require(len(positive)==4 and {(r['clock_hz'],r['rate']) for r in positive}=={(c,r) for c in (50000000,28125000) for r in (192000,384000)},'four native matrices')
    require({r['name'] for r in negative}=={'negative-frame-tag','negative-publication','negative-duration'},'native negatives')
    evidence=ROOT/'docs/opl-alignment-evidence';evidence.mkdir(exist_ok=True);files={}
    def collect(source,name):
        require(name not in files,'unique evidence');shutil.copy2(source,evidence/name);files[name]=sha(evidence/name)
    for run in result['runs']:
        path=folder/run['name']
        for name,digest in run['artifact_hashes'].items():
            require(sha(path/name)==digest,'native artifact '+run['name']+'/'+name);collect(path/name,run['name']+'-'+name)
        if run['result']=='pass':
            a=run['analysis'];require(a['frames']==16384 and all(a[k] for k in ('exact_two_states','exact_cms_reference','exact_joined_frames')),'native exact coverage')
            require(a['opl_cms_publication_latency_cycles']==25 and a['collector_latency_cycles']==[43,55] and a['integer_float_state_max_error_volts']<1e-6,'timestamp and arithmetic')
        else:
            log=path/('analysis.log' if (path/'analysis.log').exists() else 'simulation.log');require(run['assertion'] in log.read_text(),'specific native rejection')
            if run['mutant_sha256']:
                mutant=path/'sb_opl_prefilter.sv';require(sha(mutant)==run['mutant_sha256'],'native mutant identity');collect(mutant,run['name']+'-mutant.sv')
        collect(path/'build.log',run['name']+'-build.log')
    for name in ('inputs.json','result.json'):collect(folder/name,'native-'+name)
    join_folder=ROOT/'build/audio-frame-sum-qualified';join=read(join_folder/'result.json');check(join)
    require(join['result']=='pass' and join['source_hashes']==read(join_folder/'inputs.json')['source_hashes'],'identified join suite')
    require(len(join['runs'])==3 and sum(r['result']=='rejected' for r in join['runs'])==2 and join['runs'][0]['metrics']['output_frames']==4353,'join stress and controls')
    for run in join['runs']:
        for name,digest in run['artifact_hashes'].items():
            source=join_folder/run['name']/name;require(sha(source)==digest,'join artifact identity');collect(source,'join-'+run['name']+'-'+name)
    for name in ('inputs.json','result.json'):collect(join_folder/name,'join-'+name)
    area_folder=ROOT/'build/audio-alignment-area';pre=read(area_folder/'inputs.json');check(pre);area={}
    number=lambda pattern,text:int(re.search(pattern,text).group(1).replace(',',''))
    keys=[f'{t}-opl-{c}-{r}' for t in ('cv','civ') for c in (50000000,28125000) for r in (192000,384000)]+[f'{t}-join-0-0' for t in ('cv','civ')]
    for key in keys:
        path=area_folder/key;manifest=read(path/'sources.json');check(manifest)
        require(manifest['sources']==pre['source_hashes'] and not any(manifest[k] for k in ('fitter_run','timing_closed','board_test')),'area identities and scope')
        target,mode,clock,rate=key.split('-');require(manifest['mode']==mode and manifest['clock_hz']==int(clock) and manifest['output_hz']==int(rate),'area configuration')
        require(manifest['top']==('sb_opl_prefilter' if mode=='opl' else 'sb_audio_frame_sum') and manifest['tag_bits']==32,'area top and width')
        summary=path/'reports/sb_audio_alignment_area.map.summary';report=path/'reports/sb_audio_alignment_area.map.rpt';small=summary.read_text();text=report.read_text()
        require('Successful' in small and '276027' not in text,'successful unambiguous map')
        logic=number(r'Estimate of Logic utilization \(ALMs needed\)\s*;\s*([\d,]+)',text) if target=='cv' else number(r'Total logic elements\s*:\s*([\d,]+)',small)
        mult=number(r'Total DSP Blocks\s*:\s*([\d,]+)',small) if target=='cv' else number(r'Embedded Multiplier 9-bit elements\s*:\s*([\d,]+)',small)
        memory=number(r'Total (?:block )?memory bits\s*:\s*([\d,]+)',small);require(memory==0 and mult==(0 if mode=='join' else 3 if target=='cv' else 8),'RAM and MAC resource contract')
        area[key]=dict(logic=logic,logic_unit='estimated ALM' if target=='cv' else 'LE',registers=number(r'Total registers\s*:\s*([\d,]+)',small),
            multipliers=mult,multiplier_unit='DSP block' if target=='cv' else '9-bit element',memory_bits=memory,manifest=manifest)
        for item in (path/'sources.json',path/'quartus.log',summary,report):collect(item,key+'-'+item.name)
    collect(area_folder/'inputs.json','area-inputs.json')
    hdl_folder=ROOT/'build/hdl-audio-alignment';hdl=read(hdl_folder/'result.json');check(hdl)
    require(hdl['result']=='pass' and len(hdl['tests'])==6 and sum(t['result']=='rejected' for t in hdl['tests'])==2,'original regression')
    for test in hdl['tests']:collect(hdl_folder/test['name']/'simulation.log','hdl-'+test['name']+'.log')
    collect(hdl_folder/'result.json','hdl.json')
    for name in ('cms-complex-validation.json','cms-prefilter-validation.json','cms-alias-validation.json','audio-aperture-validation.json','audio-decimator-validation.json','audio-normalize-validation.json','mixer-equiv-validation.json','dac-volume-validation.json','dac-switched-validation.json','opl-validation.json','cms-validation.json','card-validation.json'):
        previous=read(ROOT/'docs'/name);check(previous)
        for item in previous.get('area',{}).values():
            if 'manifest' in item:check(item['manifest'])
    inventory=read(ROOT/'docs/reference-inventory.json');require(len(inventory['files'])==53,'reference inventory count')
    for item in inventory['files']:require(sha(ROOT/'reference/snark-barker'/item['path'])==item['sha256'],'reference byte identity')
    total=sum(r['analysis']['frames'] for r in positive);fast=sum(r['analysis']['fast_states'] for r in positive)
    require(total==65536 and fast==393218,'full totals');worst=max(r['analysis']['continuous_max_error_volts'] for r in positive);rms=max(r['analysis']['continuous_rms_error_volts'] for r in positive)
    image=ROOT/'outputs/Audio-Alineacion.png';plot(positive,image)
    report=ROOT/'outputs/OPL2-y-Alineacion-de-Audio.md'
    report.write_text(f'''# OPL2 y alineación de audio

20 de octubre de 2026. Nueva rama equivalente OPL2 a **1,536 MHz**, con carga
compartida y polos de mezcla. OPL2 y CMS publican a cierre +25 ciclos. Una
suma por índice reúne las tres contribuciones aunque lleguen en momentos
distintos y satura con aviso cuando se excede el rango.

Pasan **65.536 muestras sumadas** y **393.218 ventanas rápidas**, en cuatro
combinaciones de 50/28,125 MHz y 192/384 kHz. La comparación de estados OPL,
medias, muestras CMS, índices y suma es exacta. Los cambios de frecuencia,
volumen y mute conservan la fase y la cola RC correspondiente. CMS continúa
funcionando cuando se silencia OPL.

**El DSP aporta datos sintéticos ya filtrados**, con demora variable. Esta
prueba aún no conecta su DAC real ni completa la cadena de volumen, FIR y PCM.
Las fuentes OPL/CMS sí son los núcleos fijados, consumidos sin modificarlos.

![Error numérico y latencia de publicación](Audio-Alineacion.png)

El mayor error observado frente a la misma red continua es {worst*1e6:.2f} µV
equivalentes y el mayor RMS es {rms*1e6:.4f} µV. Las escalas PCM→voltios son
de ensayo, pendientes de calibración física; estas cifras no certifican la
respuesta de una tarjeta ni constituyen una cota general de alias o distorsión.

El colector pasa además **4.353 sumas aisladas**, con llegadas desiguales,
una muestra por ciclo, wrap de índices, saturación y cuatro fallos de protocolo.
Se detectan cinco variantes erróneas entre ambas baterías: índice incorrecto,
publicación adelantada, duración ignorada, suma que envuelve e índices ignorados.
Pasa de nuevo la regresión original, incluidos sus dos controles negativos.

| Bloque aislado | Cyclone V | Cyclone IV E |
|---|---:|---:|
| Rama OPL2 | 499–503 ALM, 3 DSP | 1.470–1.489 LE, 8 multiplicadores de 9 bits |
| Suma con índices de 32 bits | 241 ALM, 0 DSP | 644 LE, 0 multiplicadores |

Sin RAM en ambos bloques. Son diez estimaciones Analysis & Synthesis; no hay
fitting ni cierre temporal. No incluyen los generadores ni la cadena completa
y no deben sumarse al total histórico de la tarjeta como si fueran su nuevo total.

El siguiente paso es **conectar el DAC DSP real y componer la cadena de salida**,
con unidades y reset coherentes y sin duplicar las ganancias ya incluidas.
La calibración física y otros casos de periféricos siguen pendientes.

Reproducción y contrato: docs/opl-alignment.md. Evidencia y hashes:
docs/opl-alignment-validation.json y opl-alignment-evidence/. Bloques propios MIT;
banco con OPL/CMS GPL-3.0-or-later. Se conservan las licencias por archivo.
El paquete excluye referencia, firmware, herramientas y bitstreams. No hay
integración de máquina, publicación ni programación de placa.
''',encoding='utf-8')
    result.update(total_outputs=total,total_fast_windows=fast,join_validation=join,area=area,evidence_hashes=files,hdl_regression=hdl,
        previous_sources_unchanged=True,reference_intact=True,documentation_sha256=sha(ROOT/'docs/opl-alignment.md'),
        packager_sha256=sha(Path(__file__)),plot_sha256=sha(image))
    (ROOT/'docs/opl-alignment-validation.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    paths=[ROOT/n for n in ('README.md','LICENSE','.gitignore')]
    for directory in ('rtl','tests','tools','synth','docs','LICENSES','config'):
        paths.extend(p for p in (ROOT/directory).rglob('*') if p.is_file() and '__pycache__' not in p.parts)
    archive=ROOT/'outputs/snark-barker-fpga-alineacion-audio.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for path in sorted(paths):
            require(path.suffix.lower() not in ('.hex','.bin','.mem','.exe','.wav','.voc','.s16','.sof','.rbf','.uc','.zip','.pdf','.vvp'),'excluded '+str(path));z.write(path,path.relative_to(ROOT).as_posix())
        for path in (report,image):z.write(path,path.name)
    with zipfile.ZipFile(archive) as z:require(z.testzip() is None and not any(n.startswith(('reference/','work/','build/')) for n in z.namelist()),'archive integrity and exclusions')
    (ROOT/'outputs/SHA256SUMS-alineacion-audio.txt').write_text(''.join(f'{sha(p)}  {p.name}\n' for p in (archive,report,image)),encoding='utf-8')
    print('PASS OPL alignment package: exact native composition, synthetic DSP scope, join stress, controls, ten maps and preserved references')
    print(total,'joined outputs;',fast,'fast windows;',archive.stat().st_size,'archive bytes')
if __name__=='__main__':main()
