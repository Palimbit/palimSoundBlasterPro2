#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Package isolated equivalent mixer, source identities and owned evidence."""
import csv,json,math,os,re,shutil,sys,zipfile
from pathlib import Path
from qualify_card import ROOT,sha,require
from mixer_reference import verify_reference
from mixer_model import emit_coefficients,transfer

def read(path):return json.loads(path.read_text(encoding='utf-8'))
def check(result):
    for name,digest in result.get('source_hashes',result.get('sources',{})).items():require(sha(ROOT/name)==digest,'source '+name)

def main():
    folder=ROOT/'build/mixer-equiv-qualified';result=read(folder/'result.json');check(result)
    require(read(folder/'input_manifest.json')['source_hashes']==result['source_hashes'],'pre-compilation identities')
    require(result['result']=='pass' and {(r['clock_hz'],r['sample_hz']) for r in result['runs']}=={(c,r) for c in (50000000,28125000) for r in (192000,384000)},'full positive matrix')
    require({n['name'] for n in result['negative_controls']}=={'negative-live-input','negative-swap-cms','negative-opl-scale'} and all(n['result']=='rejected' for n in result['negative_controls']),'negative matrix')
    require(verify_reference()==result['reference'],'topology and independent numeric checks')
    require((ROOT/'rtl/analog/sb_mixer_equiv_coeffs.svh').read_text(encoding='utf-8')==emit_coefficients(),'coefficient provenance')
    evidence=ROOT/'docs/mixer-equiv-evidence';evidence.mkdir(exist_ok=True);files={}
    def collect(source,name):
        require(name not in files,'unique evidence name');shutil.copy2(source,evidence/name);files[name]=sha(evidence/name)
    for run in result['runs']:
        path=folder/run['name'];require(sha(path/'trace.csv')==run['trace_sha256'],'qualified trace')
        require(max(run['analysis']['max_float_error_volts'])<.00001,'nominal numerical precision')
        for name in ('trace.csv','simulation.log','compile.log'):collect(path/name,run['name']+'-'+name)
    for run in result['negative_controls']:
        path=folder/run['name'];require(sha(path/'sb_mixer_equiv.sv')==run['mutant_sha256'],'mutant identity')
        require(sha(path/'simulation.log')==run['log_sha256'],'negative simulation log')
        log=path/'simulation.log'
        if run['analysis_log_sha256']:
            log=path/'analysis.log';require(sha(log)==run['analysis_log_sha256'],'negative analysis log');collect(log,run['name']+'-analysis.log')
        require(run['assertion'] in log.read_text(encoding='utf-8'),'specific negative cause')
        collect(path/'simulation.log',run['name']+'.log')
    collect(folder/'result.json','suite.json');collect(folder/'input_manifest.json','inputs.json')
    hdl_folder=ROOT/'build/hdl-mixer-equiv';hdl=read(hdl_folder/'result.json');check(hdl)
    require(len(hdl['tests'])==6 and sum(t['result']=='rejected' for t in hdl['tests'])==2,'original regression')
    for test in hdl['tests']:collect(hdl_folder/test['name']/'simulation.log','hdl-'+test['name']+'.log')
    collect(hdl_folder/'result.json','hdl.json');area={}
    number=lambda pattern,text:int(re.search(pattern,text).group(1).replace(',',''))
    for target in ('cv','civ'):
        for rate in (192000,384000):
            name=f'{target}-{rate}';path=ROOT/'build/mixer-equiv-area'/name;manifest=read(path/'source_manifest.json');check(manifest)
            require(manifest['top']=='sb_mixer_equiv' and manifest['sample_hz']==rate,'synthesis target/rate')
            require(manifest['sources']==read(ROOT/'build/mixer-equiv-area/input_manifest.json')['source_hashes'],'area inputs')
            require(not manifest['fitter_run'] and not manifest['timing_closed'] and not manifest['board_test'],'area-only scope')
            summary=(path/'reports/sb_mixer_equiv_area.map.summary').read_text();report=(path/'reports/sb_mixer_equiv_area.map.rpt').read_text()
            require('Successful' in summary and '276027' not in report,'successful synthesis, no ambiguous RAM')
            logic=number(r'Estimate of Logic utilization \(ALMs needed\)\s*;\s*([\d,]+)',report) if target=='cv' else number(r'Total logic elements\s*:\s*([\d,]+)',summary)
            dsp=number(r'Total DSP Blocks\s*:\s*([\d,]+)',summary) if target=='cv' else number(r'Embedded Multiplier 9-bit elements\s*:\s*([\d,]+)',summary)
            memory=number(r'Total (?:block )?memory bits\s*:\s*([\d,]+)',summary);require(memory==0,'no RAM')
            area[name]=dict(logic=logic,registers=number(r'Total registers\s*:\s*([\d,]+)',summary),multipliers=dsp,memory_bits=memory,manifest=manifest)
            for name2 in ('source_manifest.json','quartus.log'):collect(path/name2,name+'-'+name2)
            for name2 in ('sb_mixer_equiv_area.map.rpt','sb_mixer_equiv_area.map.summary'):collect(path/'reports'/name2,name+'-'+name2)
    collect(ROOT/'build/mixer-equiv-area/input_manifest.json','area-inputs.json')
    for name in ('dac-volume-validation.json','dac-switched-validation.json','dac-linear-validation.json','card-validation.json','cms-validation.json','opl-validation.json'):
        previous=read(ROOT/'docs'/name);check(previous)
        for measurement in previous.get('area',{}).values():
            if 'manifest' in measurement:check(measurement['manifest'])
    sys.path.insert(0,str(ROOT/'work/plot-deps'));cache=ROOT/'work/mixer-matplotlib';cache.mkdir(exist_ok=True);os.environ['MPLCONFIGDIR']=str(cache)
    import numpy as np
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,(ax,bx)=plt.subplots(2,1,figsize=(10,8),layout='constrained');hz=np.geomspace(10,50000,700)
    for index,label,color in [(0,'DSP: tensión DIGITAL_OUT','#c56c2a'),(1,'OPL: tensión antes de R35','#277bc3'),(2,'CMS: tensión equivalente 1500 Ω × corriente','#228e79')]:
        ax.semilogx(hz,[20*math.log10(abs(transfer(f)[index])) for f in hz],label=label,color=color)
    ax.set(xlabel='Frecuencia (Hz)',ylabel='Ganancia nominal (dB)',title='Respuesta equivalente con las unidades de entrada definidas',ylim=(-75,0));ax.grid(which='both',alpha=.2);ax.legend(fontsize=9)
    selected=next(r for r in result['runs'] if r['clock_hz']==50000000 and r['sample_hz']==192000)
    trace=folder/selected['name']/'trace.csv';t=[];left=[];right=[]
    with trace.open(newline='') as stream:
        for row in csv.DictReader(stream):
            if int(row['segment'])==3 and int(row['index'])<192:
                t.append(1e6*int(row['index'])/192000);left.append(int(row['left'])/(1<<28));right.append(int(row['right'])/(1<<28))
    bx.plot(t,left,label='Salida izquierda',color='#277bc3');bx.plot(t,right,label='Salida derecha',color='#c56c2a')
    bx.set(xlabel='Tiempo desde el cambio (µs)',ylabel='Tensión incremental (V)',title='RTL: OPL pasa a cero y entra sólo CMS izquierdo (1 V equivalente)');bx.grid(alpha=.2);bx.legend()
    fig.suptitle('Mezclador aislado; escalas digitales de los chips todavía sin calibrar',fontsize=12)
    chart=ROOT/'outputs/Mezcla-Equivalente-Respuesta.png';fig.savefig(chart,dpi=150);plt.close(fig)
    total=sum(r['analysis']['samples'] for r in result['runs']);error=max(max(r['analysis']['max_float_error_volts']) for r in result['runs'])
    total_text=f'{total:,}'.replace(',','.');error_text=f'{error*1e9:.2f}'.replace('.',',')
    report=ROOT/'outputs/Mezcla-Equivalente.md'
    report.write_text(f'''# Mezcla equivalente para una salida digital portátil

19 de octubre de 2026. Se ha añadido un mezclador estéreo opcional que conserva
las cargas y los filtros previos de OPL2 y CMS, además de la rama DSP. Usa
ecuaciones equivalentes y un multiplicador compartido. **No reproduce la
entrega de potencia ni sustituye todavía el mezclador digital de la tarjeta.**

OPL2 carga simultáneamente las dos ramas de mezcla. Los dos CMS suman sus
corrientes del mismo lado antes del filtro, manteniendo los canales separados.
Se han comprobado trece grupos de pads y veintiún componentes contra las
referencias fijadas. No se han copiado OPL2, firmware ni planos.

Pasan **{total_text} muestras** a 50 y 28,125 MHz, con tasas de 192/384 kHz.
Los siete estados coinciden exactamente con el modelo entero. En los estímulos
nominales, el máximo error frente al cálculo en voltios es **{error_text} nV**;
es precisión numérica del modelo ideal, no una medición de fidelidad física.
Los tramos de saturación verifican el límite numérico y su indicador; no
representan recorte analógico. Las ecuaciones también coinciden con dos
cálculos independientes, por autovalores y por impedancias.

Se rechazan entradas vivas durante el cálculo, canales CMS intercambiados y
escala OPL alterada. Pasan además la regresión del prototipo y sus dos
controles negativos. Las cuatro entradas quedan capturadas y reset o
deshabilitación cancelan resultados pendientes.

## Recursos del bloque aislado

| FPGA y muestreo | Lógica estimada | Registros | Multiplicadores |
|---|---:|---:|---:|
'''+''.join(f'| {"Cyclone V" if key.startswith("cv-") else "Cyclone IV"}, {key.split("-")[1]} Hz | {value["logic"]} {"ALM" if key.startswith("cv-") else "LE"} | {value["registers"]} | {value["multipliers"]} {"DSP" if key.startswith("cv-") else "elementos de 9 bits"} |\n' for key,value in area.items())+'''
Sin RAM. Hay 28 productos y confirmación a los 29 ciclos; se requieren 30 ciclos
entre capturas. El caso probado más exigente permite al menos 73. Las cifras
son de Analysis & Synthesis: sin fitting, cierre de temporización ni placa.
No deben sumarse a otras estimaciones como si el conjunto ya estuviera medido.

![Respuesta y separación de canales](Mezcla-Equivalente-Respuesta.png)

## Qué falta

Las entradas están en unidades físicas definidas, no en PCM arbitrario.
**Falta fijar la escala absoluta desde los modelos digitales de OPL2 y CMS**,
normalizar la salida y completar remuestreo/antialias. No se deben conectar
directamente las salidas actuales de 16 bits. El DSP entra después de su
filtro y mute, evitando duplicar su ganancia de mezcla. No hay mute global.

Los modelos detallados anteriores se conservan como referencia. Documentación
y reproducción: docs/mixer-equiv.md; evidencia con hashes:
docs/mixer-equiv-validation.json. El paquete contiene fuentes propias y
resultados, sin firmware, documentos externos, ejecutables ni bitstreams.
''',encoding='utf-8')
    result.update(area=area,hdl_regression=hdl,evidence_hashes=files,previous_sources_unchanged=True,
        chart_sha256=sha(chart),packager_sha256=sha(Path(__file__)),documentation_sha256=sha(ROOT/'docs/mixer-equiv.md'))
    (ROOT/'docs/mixer-equiv-validation.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    paths=[ROOT/name for name in ('README.md','LICENSE','.gitignore')]
    for directory in ('rtl','tests','tools','synth','docs','LICENSES','config'):
        paths.extend(p for p in (ROOT/directory).rglob('*') if p.is_file() and '__pycache__' not in p.parts)
    archive=ROOT/'outputs/snark-barker-fpga-mezcla.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for path in sorted(paths):
            require(path.suffix.lower() not in ('.hex','.bin','.mem','.exe','.wav','.voc','.s16','.sof','.rbf','.uc','.zip','.pdf'),'excluded '+str(path))
            z.write(path,path.relative_to(ROOT).as_posix())
        z.write(report,report.name);z.write(chart,chart.name)
    with zipfile.ZipFile(archive) as z:require(z.testzip() is None and not any(n.startswith(('reference/','work/','build/')) for n in z.namelist()),'archive integrity and exclusions')
    (ROOT/'outputs/SHA256SUMS-mezcla.txt').write_text(''.join(f'{sha(p)}  {p.name}\n' for p in (archive,report,chart)),encoding='utf-8')
    print('PASS mixer package: sources, reference, traces, controls, area and exclusions')
    print(total,'samples;',error*1e9,'nV nominal numerical error; archive',archive.stat().st_size,'bytes')
if __name__=='__main__':main()
