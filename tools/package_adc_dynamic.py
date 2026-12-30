#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Package source-identified variable ADC evidence; never package private ROMs."""
import json,os,shutil,sys,zipfile
from pathlib import Path
from qualify_card import ROOT,sha,require
from qualify_adc_dynamic import rows,analyze

def read(path):return json.loads(path.read_text(encoding='utf-8'))
def check_sources(hashes):
    for name,digest in hashes.items():require(sha(ROOT/name)==digest,'source identity '+name)

def conversions(trace,case):
    group=[];output=[]
    for r in trace:
        if r['case']!=case:continue
        if r['event']=='compare':group.append(r)
        elif r['event']=='converted':output.append((group,r));group=[]
    return output

def plot(path,result):
    os.environ['MPLCONFIGDIR']=str(ROOT/'work/adc-dynamic-matplotlib');sys.path.insert(0,str(ROOT/'work/plot-deps'))
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    trace=rows(ROOT/'build/adc-dynamic-final/creative-50000000/trace.csv');pairs=conversions(trace,1)
    group,converted=next((g,r) for g,r in pairs if r['value']!=g[0]['value'] and r['value']!=g[-1]['value'])
    start=group[0]['cycle'];last=group[-1]['cycle'];inputs=[r for r in trace if r['case']==1 and r['event']=='input' and start<=r['cycle']<=last]
    fig,axes=plt.subplots(2,2,figsize=(12,8),layout='constrained');sar,held,series,timing=axes.flat
    sar.step([(r['cycle']-start)/50 for r in inputs],[r['value'] for r in inputs],where='post',label='Entrada variable',color='#386f8e')
    sar.plot([(r['cycle']-start)/50 for r in group],[r['aux'] for r in group],'o:',label='8 pruebas DAC observadas',color='#ba784b')
    sar.axhline(converted['value'],color='#688a66',ls='--',label=f"Código publicado: {converted['value']}")
    sar.set(title='Una conversión con entrada variable',xlabel='Desde la primera comparación (µs)',ylabel='Código de 8 bits');sar.legend(fontsize=9)
    dma=[r for r in trace if r['case']==10 and r['event']=='dma'][1];produced=[r for r in trace if r['case']==10 and r['event']=='converted' and r['cycle']<dma['cycle']][-1]
    start=produced['cycle'];finish=dma['cycle'];changes=[r for r in trace if r['case']==10 and r['event']=='input' and start<r['cycle']<=finish]
    ts=[0]+[(r['cycle']-start)/50 for r in changes]+[(finish-start)/50];vs=[produced['aux']]+[r['value'] for r in changes]+[changes[-1]['value'] if changes else produced['aux']]
    held.step(ts,vs,where='post',label='Entrada del comparador',color='#386f8e')
    held.plot([0,(finish-start)/50],[produced['value']]*2,label='Byte publicado, retenido hasta DMA',color='#ba784b',lw=2)
    held.scatter([(finish-start)/50],[dma['value']],color='#688a66',label='Byte leído por DMA',zorder=3)
    held.set(title='El dato pendiente resiste cambios de entrada',xlabel='Tiempo esperando DMA (µs)',ylabel='Código de 8 bits');held.legend(fontsize=9)
    series.plot(range(len(pairs)),[g[0]['value'] for g,r in pairs],label='Entrada en primera comparación',color='#92aab8',lw=1)
    series.plot(range(len(pairs)),[r['value'] for g,r in pairs],label='Resultado SAR comprobado',color='#386f8e',marker='.',lw=1)
    series.set(title='64 lecturas directas con señal triangular',xlabel='Conversión',ylabel='Código de 8 bits');series.legend(fontsize=9)
    for i,run in enumerate(result['runs']):
        c=run['analysis']['cases'];low=min(p['minimum_comparison_span_cycles'] for p in c)/run['clock_hz']*1e6;high=max(p['maximum_comparison_span_cycles'] for p in c)/run['clock_hz']*1e6
        timing.plot([low,high],[i,i],marker='|',markersize=12,lw=3,color='#386f8e')
    timing.set(yticks=range(4),yticklabels=[f"{r['profile'].capitalize()} · {r['clock_hz']/1e6:g} MHz" for r in result['runs']],xlabel='Primera→última comparación (µs simulados)',title='Ventana observada de las ocho decisiones')
    for ax in axes.flat:ax.grid(alpha=.2)
    fig.suptitle('ADC variable y transporte por DMA',fontsize=16)
    fig.supxlabel('Comparador ideal, firmware local y JT8051 fijado · no hay retención de entrada durante toda la conversión.\nLa ventana mostrada corresponde a la simulación; filtros de micrófono, AGC y tiempos físicos siguen pendientes.',fontsize=10)
    fig.savefig(path,dpi=150);plt.close(fig)

def main():
    folder=ROOT/'build/adc-dynamic-final';result=read(folder/'result.json');check_sources(result['source_hashes'])
    require(result['result']=='pass' and not result['probe'] and not result['rtl_changed'],'final unchanged ADC implementation')
    require(result['source_hashes']==read(folder/'inputs.json')['source_hashes'],'matching ADC source manifest')
    require({(r['profile'],r['clock_hz']) for r in result['runs']}=={(p,c) for p in ('creative','anchor') for c in (50000000,28125000)},'four firmware/clock cases')
    for name,digest in result['tools'].items():require(sha(Path(name))==digest,'ADC tool identity')
    require(result['firmware_hashes']==dict(creative=sha(ROOT/'work/firmware-compare/sbv202.hex'),anchor=sha(ROOT/'reference/snark-barker/firmware/sb.hex')),'private ROM identity')
    for name,digest in result['jt8051']['generated'].items():require(sha(ROOT/'build/mcu-deps'/name)==digest,'generated MCU identity')
    evidence=ROOT/'docs/adc-dynamic-evidence';evidence.mkdir(exist_ok=True);files={}
    def collect(source,name):
        require(name not in files,'unique ADC evidence');shutil.copy2(source,evidence/name);files[name]=sha(evidence/name)
    for run in result['runs']+result['negative_controls']:
        if 'artifact_hashes' not in run:continue
        for name,digest in run['artifact_hashes'].items():
            source=folder/run['name']/name;require(sha(source)==digest,'ADC trace or log identity');collect(source,run['name']+'-'+name)
        if run['result']=='pass':require(analyze(folder/run['name'],run['clock_hz'])==run['analysis'],'independent analysis reproduction')
        elif run['mutant_sha256']:
            source=folder/('compile-'+run['name'].removeprefix('creative-'))/('sb_card_mcu.sv' if 'comparator' in run['name'] else 'sb_card_bridge.sv')
            require(sha(source)==run['mutant_sha256'],'isolated ADC mutant identity');collect(source,run['name']+'-mutant.sv')
    negatives=result['negative_controls'];require({r['name'] for r in negatives}=={'creative-negative-comparator','creative-negative-duplex','false-sample-hold'} and all(r['result']=='rejected' for r in negatives),'two RTL negatives and false sample-hold control')
    for compiled in sorted(folder.glob('compile-*')):
        for name in ('compile.log','build.log'):collect(compiled/name,compiled.name+'-'+name)
    for name in ('inputs.json','result.json'):collect(folder/name,name)
    hfolder=ROOT/'build/hdl-adc-dynamic-final';hdl=read(hfolder/'result.json');check_sources(hdl['sources'])
    require(hdl['result']=='pass' and len(hdl['tests'])==6 and sum(r['result']=='rejected' for r in hdl['tests'])==2,'fresh original regression')
    for run in hdl['tests']:
        for name in ('simulation.log','build.log'):collect(hfolder/run['name']/name,'hdl-'+run['name']+'-'+name)
    collect(hfolder/'result.json','hdl.json')
    baseline_path=ROOT/'docs/card-validation.json';baseline=read(baseline_path)
    for name,digest in baseline['source_hashes'].items():
        if name.startswith(('rtl/','reference/')):require(sha(ROOT/name)==digest,'historical production sources unchanged')
    for target,area in baseline['area'].items():
        check_sources(area['manifest']['sources']);require(not area['manifest']['fitter_run'] and not area['manifest']['timing_closed'],'historical synthesis scope')
        for name in ('sources.json','sb_card_area.map.summary','sb_card_area.map.rpt'):
            source=ROOT/'docs/card-evidence'/(target+'-'+name);require(sha(source)==baseline['evidence_hashes'][target+'-'+name],'reused card map identity');collect(source,'reused-'+target+'-'+name)
    collect(baseline_path,'reused-card-validation.json')
    inventory=read(ROOT/'docs/reference-inventory.json');require(len(inventory['files'])==53,'Snark reference count')
    for entry in inventory['files']:require(sha(ROOT/'reference/snark-barker'/entry['path'])==entry['sha256'],'Snark reference byte identity')
    totals={key:sum(r['analysis'][key] for r in result['runs']) for key in ('total_read_samples','total_comparisons')}
    host=sum(c['read_samples'] for r in result['runs'] for c in r['analysis']['cases'] if c['case'] in (0,1,2,3,4,17));dma=totals['total_read_samples']-host
    require(totals==dict(total_read_samples=3524,total_comparisons=28256) and host==1572 and dma==1952,'full ADC coverage totals')
    image=ROOT/'outputs/ADC-Variable-y-DMA.png';plot(image,result)
    natural_cases=(1,2,11,12,13,14);varied=sum(c['changing_input_conversions'] for r in result['runs'] for c in r['analysis']['cases'] if c['case'] in natural_cases)
    different=sum(c['results_different_from_first_input'] for r in result['runs'] for c in r['analysis']['cases'] if c['case'] in natural_cases)
    report=ROOT/'outputs/ADC-Variable-y-DMA.md'
    report.write_text(f'''# ADC variable y captura DMA

Pasan Creative 2.02 y Anchor a 50 y 28,125 MHz: **52 casos**, **3.524 bytes
leídos** y **28.256 comparaciones observadas**. Se comprueban por separado
las ocho decisiones SAR, el byte publicado y el transporte de host o DMA.
Los 1.572 bytes de host y 1.952 bytes DMA llegan sin alteraciones.

![ADC y retención de DMA](ADC-Variable-y-DMA.png)

La entrada cambia durante **{varied} conversiones** con triangular o alternancia.
En **{different}** de ellas el resultado difiere del valor de la primera
comparación y coincide con la reconstrucción de las ocho decisiones.
El modelo actual no retiene la entrada durante toda la conversión; suponer
esa retención daría resultados distintos. Esto es fidelidad de la conducta
digital simulada, sin certificación del circuito físico.

Se recorren los **256 códigos** por ADC directo y en bloques DMA de 257 bytes,
incluidos 0 y 255. También pasan el bloque mínimo de un byte, los comandos
24h/2Ch/99h/98h y tres bloques consecutivos por cada modo auto-init.
Se retiene DMA unos 250 µs en puntos seleccionados mientras cambia la entrada:
el byte pendiente permanece estable. Se verifican dirección del bus, una sola
concesión por strobe, mailbox de comandos vacío y una IRQ por bloque.

Un reset DSP con dato pendiente cancela la captura y mantiene el perfil.
El firmware puede completar decisiones de otra muestra antes de publicar su
byte mientras espera DMA; esa muestra se distingue del dato ya publicado.
Tras reset se recibe 19, sin arrastrar el 255 anterior.

Se rechazan dos mutantes RTL: comparador con igualdad incorrecta y DMA de
captura enviado al mailbox de comandos. Otro control rechaza la referencia
equivocada que retiene la primera entrada. La regresión original pasa y
rechaza sus dos mutantes. El **RTL y los recursos no cambian**.

Faltan el filtro de entrada de micrófono y AGC, la adaptación de entrada de
la plataforma y el contraste con hardware. No se ensaya aquí un bloque completo
de 65.536 bytes, el 8237 real, la captura simultánea con reproducción ni los
tiempos físicos del comparador/DAC. La ventana de comparaciones registrada
pertenece al JT8051 fijado y no acredita por sí sola la tasa física de captura.

Contrato y reproducción: docs/adc-dynamic.md. Resultados y hashes:
docs/adc-dynamic-validation.json y adc-dynamic-evidence/. El banco compuesto
es GPL-3.0-or-later y el análisis propio MIT. Las ROM sólo se usan localmente.
El paquete contiene fuentes/documentos y evidencia nueva, excluyendo firmware,
referencias, microcódigo, herramientas, ejecutables y productos de programación.
Los mapas históricos de tarjeta se verifican por hash; no hay nueva síntesis,
fitting o integración de máquina.
''',encoding='utf-8')
    result.update(totals=dict(**totals,host_bytes=host,dma_bytes=dma,cases=52,natural_changing_input_conversions=varied,natural_results_different_from_first_input=different),
        reused_card_area=baseline['area'],reused_card_validation_sha256=sha(baseline_path),hdl_regression=hdl,
        build_configuration=dict(makefiles_preload='tools/low_disk_make.mk',sha256=sha(ROOT/'tools/low_disk_make.mk'),precompiled_headers=False),
        reference_intact=True,evidence_hashes=files,documentation_sha256=sha(ROOT/'docs/adc-dynamic.md'),packager_sha256=sha(Path(__file__)),plot_sha256=sha(image))
    validation=ROOT/'docs/adc-dynamic-validation.json';validation.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    paths=[ROOT/n for n in ('README.md','LICENSE','.gitignore')]
    for directory in ('rtl','tests','tools','synth','LICENSES','config'):paths.extend(p for p in (ROOT/directory).rglob('*') if p.is_file() and '__pycache__' not in p.parts)
    paths.extend(p for p in (ROOT/'docs').iterdir() if p.is_file());paths.extend(p for p in evidence.iterdir() if p.is_file())
    archive=ROOT/'outputs/snark-barker-fpga-adc-variable.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('BUNDLE-NOTES.txt','Source and documentation snapshot with adc-dynamic evidence only. Historical raw evidence stays in earlier packages. Excludes ROMs, reference cores, microcode, tools, build products and board programming files. No fitting, board test or publication.\n')
        for p in sorted(paths):
            require(p.suffix.lower() not in ('.hex','.bin','.mem','.exe','.uc','.wav','.voc','.s16','.sof','.rbf','.zip','.pdf','.vvp'),'excluded payload '+str(p));z.write(p,p.relative_to(ROOT).as_posix())
        for p in (report,image):z.write(p,p.name)
    with zipfile.ZipFile(archive) as z:require(z.testzip() is None and not any(n.startswith(('reference/','work/','build/')) for n in z.namelist()),'ADC archive integrity and exclusions')
    (ROOT/'outputs/SHA256SUMS-adc-variable.txt').write_text(''.join(f'{sha(p)}  {p.name}\n' for p in (archive,report,image,validation)),encoding='utf-8')
    print('PASS ADC package',totals,archive.stat().st_size,'bytes')
if __name__=='__main__':main()
