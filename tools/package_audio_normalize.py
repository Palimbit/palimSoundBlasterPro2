#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Package the output-unit converter and the read-only source-unit evidence."""
import json,re,shutil,zipfile
from pathlib import Path
from qualify_card import ROOT,sha,require
from opl_context import inspect_context

def read(path):return json.loads(path.read_text(encoding='utf-8'))
def check(result):
    for name,digest in result.get('source_hashes',result.get('sources',{})).items():require(sha(ROOT/name)==digest,'source '+name)

def main():
    folder=ROOT/'build/audio-normalize-qualified';result=read(folder/'result.json');check(result)
    require(read(folder/'inputs.json')['source_hashes']==result['source_hashes'],'pre-compilation source identities')
    positive=[r for r in result['runs'] if r['result']=='pass'];negative=[r for r in result['runs'] if r['result']=='rejected']
    require(result['result']=='pass' and {r['clock_hz'] for r in positive}=={50000000,28125000} and len(positive)==2,'positive clock matrix')
    require({r['name'] for r in negative}=={'negative-truncation','negative-wrap'},'negative controls')
    require(result['full_scale_volts']==[1,2,4,8] and result['default_reference_volts']==4,'output units')
    evidence=ROOT/'docs/audio-normalize-evidence';evidence.mkdir(exist_ok=True);files={}
    def collect(source,name):
        require(name not in files,'unique evidence name');shutil.copy2(source,evidence/name);files[name]=sha(evidence/name)
    for run in result['runs']:
        path=folder/run['name'];require(sha(path/'trace.csv')==run['trace_sha256'] and sha(path/'simulation.log')==run['log_sha256'],'trace and log identities')
        collect(path/'simulation.log',run['name']+'.log')
        if run['result']=='pass':
            require(run['analysis']['pcm_centers_per_scale']==65536 and run['analysis']['max_unclipped_error_lsb']<=.5,'code centers and rounding error')
            collect(path/'trace.csv',run['name']+'-trace.csv');collect(path/'compile.log',run['name']+'-compile.log')
        else:
            require(sha(path/'sb_audio_normalize.sv')==run['mutant_sha256'],'mutant identity')
            require(sha(path/'analysis.log')==run['analysis_log_sha256'] and 'normalizer reference mismatch' in (path/'analysis.log').read_text(),'specific numerical rejection')
            collect(path/'analysis.log',run['name']+'-analysis.log')
    collect(folder/'result.json','suite.json');collect(folder/'inputs.json','inputs.json')
    audit_folder=ROOT/'build/source-levels-audit';audit=read(audit_folder/'result.json');check(audit)
    require(read(audit_folder/'inputs.json')['source_hashes']==audit['source_hashes'],'audit pre-run source identities')
    _,context=inspect_context()
    require(context==audit['opl']['context'] and not audit['changed_external_sources'] and not audit['board_test'],'read-only OPL identities still match')
    for name in ('result.json','inputs.json'):collect(audit_folder/name,'source-levels-'+name)
    hdl_folder=ROOT/'build/hdl-audio-normalize';hdl=read(hdl_folder/'result.json');check(hdl)
    require(len(hdl['tests'])==6 and sum(t['result']=='rejected' for t in hdl['tests'])==2,'required original regression')
    for test in hdl['tests']:collect(hdl_folder/test['name']/'simulation.log','hdl-'+test['name']+'.log')
    collect(hdl_folder/'result.json','hdl.json');area={}
    number=lambda pattern,text:int(re.search(pattern,text).group(1).replace(',',''))
    for target in ('cv','civ'):
        path=ROOT/'build/audio-normalize-area'/target;manifest=read(path/'sources.json');check(manifest)
        require(manifest['sources']==read(ROOT/'build/audio-normalize-area/inputs.json')['source_hashes'],'synthesis pre-run identities')
        require(manifest['top']=='sb_audio_normalize' and manifest['full_scale_volts']==4 and not manifest['fitter_run'] and not manifest['timing_closed'] and not manifest['board_test'],'area-only default reference')
        summary=(path/'reports/sb_audio_normalize_area.map.summary').read_text();report=(path/'reports/sb_audio_normalize_area.map.rpt').read_text()
        require('Successful' in summary and '276027' not in report,'successful synthesis and no ambiguous RAM')
        logic=number(r'Estimate of Logic utilization \(ALMs needed\)\s*;\s*([\d,]+)',report) if target=='cv' else number(r'Total logic elements\s*:\s*([\d,]+)',summary)
        dsp=number(r'Total DSP Blocks\s*:\s*([\d,]+)',summary) if target=='cv' else number(r'Embedded Multiplier 9-bit elements\s*:\s*([\d,]+)',summary)
        memory=number(r'Total (?:block )?memory bits\s*:\s*([\d,]+)',summary);require(memory==0 and dsp==0,'no RAM or DSP multipliers')
        area[target]=dict(logic=logic,registers=number(r'Total registers\s*:\s*([\d,]+)',summary),multipliers=dsp,memory_bits=memory,manifest=manifest)
        for name in ('sources.json','quartus.log'):collect(path/name,target+'-'+name)
        for name in ('sb_audio_normalize_area.map.rpt','sb_audio_normalize_area.map.summary'):collect(path/'reports'/name,target+'-'+name)
    collect(ROOT/'build/audio-normalize-area/inputs.json','area-inputs.json')
    for name in ('mixer-equiv-validation.json','dac-volume-validation.json','dac-switched-validation.json','card-validation.json','cms-validation.json','opl-validation.json'):
        previous=read(ROOT/'docs'/name);check(previous)
        for measurement in previous.get('area',{}).values():
            if 'manifest' in measurement:check(measurement['manifest'])
    total=sum(r['analysis']['frames'] for r in positive);total_text=f'{total:,}'.replace(',','.')
    report=ROOT/'outputs/Salida-PCM-y-Escalas.md'
    report.write_text(f'''# Salida PCM con escala explícita

19 de octubre de 2026. El nuevo normalizador opcional convierte tensiones Q28
a PCM firmado de 16 bits, con redondeo simétrico, saturación e indicadores por
canal. Admite referencias de 1, 2, 4 y 8 V. **La referencia por defecto de 4 V
es una elección de escala digital, no una calibración física de la tarjeta.**

Pasan **{total_text} muestras** entre 50 y 28,125 MHz. Se recorren los 65.536
códigos PCM en las cuatro escalas, además de transiciones de medio LSB,
extremos y entradas aleatorias. El error sin saturación no supera **0,5 LSB**.
Se detectan dos errores deliberados: truncamiento hacia cero y desbordamiento
del extremo positivo. Pasan también streaming, pausas, reset, deshabilitación
y la regresión original con sus controles negativos.

Con referencia de 4 V, una entrada de +1 V da 8192; −1 V da −8192. −4 V
produce −32768 y +4 V satura a 32767. No hay filtro, eliminación de continua
ni remuestreo dentro del normalizador. Necesita una señal ya preparada por
la cadena elegida, en las unidades declaradas.

## Área del bloque aislado con referencia de 4 V

| FPGA | Lógica estimada | Registros | Multiplicadores | RAM |
|---|---:|---:|---:|---:|
'''+''.join(f'| {"Cyclone V" if key=="cv" else "Cyclone IV"} | {value["logic"]} {"ALM" if key=="cv" else "LE"} | {value["registers"]} | {value["multipliers"]} | 0 |\n' for key,value in area.items())+'''
Son cifras de Analysis & Synthesis del normalizador: no incluyen fitting,
cierre de temporización, prueba de placa ni el coste de una tarjeta integrada.

## Revisión de las fuentes

Se han identificado las unidades digitales y las redes de referencia sin
alterar OPL2, CMS o los planos. **La calibración absoluta de OPL2/CMS sigue
abierta.** El rango publicado para el DAC no establece por sí solo la escala
del PCM del núcleo, y las condiciones de ensayo de corriente CMS difieren
de la red de dos chips de esta placa. No se han fijado ganancias arbitrarias
como si estuvieran medidas.

La documentación técnica y las fuentes primarias están en
docs/audio-normalize.md; la evidencia y sus hashes, en
docs/audio-normalize-validation.json. La revisión de amplitudes es documental
y de código; no sustituye una medición física. Los PDF y fuentes OPL externos
permanecen fuera del paquete.

El siguiente trabajo independiente es el remuestreo/antialias con estímulos
definidos. Para cerrar el balance físico faltan capturas de referencia y
medidas de cada CMS y del par bajo alimentación y carga conocidas. El nuevo
bloque permanece aislado; las implementaciones anteriores se conservan.
''',encoding='utf-8')
    result.update(source_level_audit=audit,area=area,hdl_regression=hdl,evidence_hashes=files,previous_sources_unchanged=True,
        documentation_sha256=sha(ROOT/'docs/audio-normalize.md'),packager_sha256=sha(Path(__file__)))
    (ROOT/'docs/audio-normalize-validation.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    paths=[ROOT/name for name in ('README.md','LICENSE','.gitignore')]
    for directory in ('rtl','tests','tools','synth','docs','LICENSES','config'):
        paths.extend(p for p in (ROOT/directory).rglob('*') if p.is_file() and '__pycache__' not in p.parts)
    archive=ROOT/'outputs/snark-barker-fpga-salida-pcm.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for path in sorted(paths):
            require(path.suffix.lower() not in ('.hex','.bin','.mem','.exe','.wav','.voc','.s16','.sof','.rbf','.uc','.zip','.pdf'),'excluded '+str(path));z.write(path,path.relative_to(ROOT).as_posix())
        z.write(report,report.name)
    with zipfile.ZipFile(archive) as z:require(z.testzip() is None and not any(n.startswith(('reference/','work/','build/')) for n in z.namelist()),'archive integrity and exclusions')
    (ROOT/'outputs/SHA256SUMS-salida-pcm.txt').write_text(''.join(f'{sha(p)}  {p.name}\n' for p in (archive,report)),encoding='utf-8')
    print('PASS normalization package: output units, reference review, negatives, area, hashes and exclusions')
    print(total,'frames;',archive.stat().st_size,'archive bytes')
if __name__=='__main__':main()
