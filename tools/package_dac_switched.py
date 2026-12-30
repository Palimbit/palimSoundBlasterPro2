#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Recheck switched-path measurements and prepare authored-source local package."""
import json,re,shutil,zipfile
from pathlib import Path
from qualify_card import ROOT,sha,require
from qualify_dac_switched import analyze
from switched_reference import verify_reference
from opl_context import inspect_context

def read(path):return json.loads(path.read_text(encoding='utf-8'))
def check(result):
    for name,digest in result.get('source_hashes',result.get('sources',{})).items():require(sha(ROOT/name)==digest,'source '+name)

def main():
    folder=ROOT/'build/dac-switched-final';result=read(folder/'result.json');check(result)
    require(read(folder/'input_manifest.json')['source_hashes']==result['source_hashes'],'source identities recorded before compilation')
    require(result['result']=='pass' and {(r['clock_hz'],r['sample_hz']) for r in result['runs']}=={(c,r) for c in (50000000,28125000) for r in (192000,384000)},'full positive matrix')
    require(len(result['negative_controls'])==2 and all(n['result']=='rejected' for n in result['negative_controls']),'negative controls')
    require(verify_reference()==result['reference'],'topology and independent numerical reference')
    evidence=ROOT/'docs/dac-switched-evidence';evidence.mkdir(exist_ok=True);files={}
    def collect(source,name):
        require(name not in files,'unique evidence name');shutil.copy2(source,evidence/name);files[name]=sha(evidence/name)
    for run in result['runs']:
        path=folder/run['name'];require(sha(path/'trace.csv')==run['trace_sha256'],'trace hash')
        require(analyze(path/'trace.csv',run['clock_hz'],run['sample_hz'])==run['analysis'],'reanalysis')
        for file in ('trace.csv','simulation.log'):collect(path/file,run['name']+'-'+file)
    for run in result['negative_controls']:
        path=folder/run['name'];require(sha(path/'sb_dac_switched.sv')==run['mutant_sha256'],'mutant hash')
        require(sha(path/'simulation.log')==run['log_sha256'],'negative log')
        require(run['assertion'] in (path/'simulation.log').read_text(),'negative assertion retained')
        collect(path/'simulation.log',run['name']+'.log')
    collect(folder/'result.json','suite.json')
    collect(folder/'input_manifest.json','inputs.json')
    transaction_folder=ROOT/'build/dac-switched-transactions';transactions=read(transaction_folder/'result.json');check(transactions)
    require(len(transactions['runs'])==3 and sum(r['result']=='pass' for r in transactions['runs'])==2,'transaction coverage')
    for run in transactions['runs']:
        path=transaction_folder/run['name'];require(sha(path/'simulation.log')==run['log_sha256'],'transaction log hash')
        if run['result']=='rejected':require('captured metadata remains isolated' in (path/'simulation.log').read_text(),'live metadata rejected')
        collect(path/'simulation.log','transaction-'+run['name']+'.log')
    collect(transaction_folder/'result.json','transactions.json')
    hdl_folder=ROOT/'build/hdl-dac-switched';hdl=read(hdl_folder/'result.json');check(hdl)
    require(len(hdl['tests'])==6 and sum(t['result']=='rejected' for t in hdl['tests'])==2,'original regression')
    for test in hdl['tests']:collect(hdl_folder/test['name']/'simulation.log','hdl-'+test['name']+'.log')
    collect(hdl_folder/'result.json','hdl.json');area={}
    number=lambda pattern,text:int(re.search(pattern,text).group(1).replace(',',''))
    for target in ('cv','civ'):
        for rate in (192000,384000):
            name=f'{target}-{rate}';path=ROOT/'build/dac-switched-area'/name;manifest=read(path/'source_manifest.json');check(manifest)
            require(manifest['top']=='sb_dac_switched' and manifest['sample_hz']==rate,'synthesis top/rate')
            require(not manifest['fitter_run'] and not manifest['timing_closed'],'area-only scope')
            summary=(path/'reports/sb_dac_switched_area.map.summary').read_text();report=(path/'reports/sb_dac_switched_area.map.rpt').read_text()
            require('Successful' in summary and '276027' not in report,'synthesis without ambiguous RAM')
            logic=number(r'Estimate of Logic utilization \(ALMs needed\)\s*;\s*([\d,]+)',report) if target=='cv' else number(r'Total logic elements\s*:\s*([\d,]+)',summary)
            dsp=number(r'Total DSP Blocks\s*:\s*([\d,]+)',summary) if target=='cv' else number(r'Embedded Multiplier 9-bit elements\s*:\s*([\d,]+)',summary)
            area[name]=dict(logic=logic,registers=number(r'Total registers\s*:\s*([\d,]+)',summary),multipliers=dsp,manifest=manifest)
            for file in ('source_manifest.json','quartus.log'):collect(path/file,name+'-'+file)
            for file in ('sb_dac_switched_area.map.rpt','sb_dac_switched_area.map.summary'):collect(path/'reports'/file,name+'-'+file)
    previous=read(ROOT/'docs/dac-linear-validation.json');check(previous)
    for measurement in previous['area'].values():check(measurement['manifest'])
    for name in ('card-validation.json','cms-validation.json','opl-validation.json'):check(read(ROOT/'docs'/name))
    opl=read(ROOT/'docs/opl-validation.json')['context'];_,context=inspect_context();require(opl==context,'pinned read-only OPL context')
    total=sum(r['analysis']['samples'] for r in result['runs']);error=max(max(r['analysis']['max_float_error_volts']) for r in result['runs'])
    total_text=f'{total:,}'.replace(',','.');error_text=f'{error*1e6:.2f}'.replace('.',',')
    require(all(v['multipliers']==(4 if k.startswith('cv-') else 8) for k,v in area.items()),'reported resource figures')
    chart=ROOT/'outputs/DAC-Mute-Respuesta.png';require(chart.exists(),'response chart')
    report=ROOT/'outputs/DAC-Mute-y-Acoplamiento.md'
    report.write_text(f'''# Mute y acoplamiento del DAC

18 de octubre de 2026. El nuevo bloque opcional conserva la evolución del
filtro durante el mute y el desmute, y añade el acoplamiento de salida con una
**carga de prueba de 10 kΩ**. Esa carga no confirma el valor del potenciómetro.
Es una simulación aislada de componentes ideales; todavía no está instalada
en la tarjeta ni reproduce la conmutación real del transistor.

Pasan **{total_text} muestras** con ambos relojes y frecuencias de muestreo de
192/384 kHz. Hay coincidencia exacta con el modelo entero. El error máximo
frente al modelo discreto en voltios es **{error_text} µV**. Las ecuaciones
también se contrastan con un cálculo independiente por autovalores y con
funciones de transferencia separadas.

El mute deja una caída finita en el filtro y una cola en el acoplamiento.
La cola medida sigue la constante aproximada de 0,2 s de la terminación de
prueba. Se rechazan dos errores introducidos a propósito: usar código DAC cero
como mute y borrar los estados al mutear. Pasan además las pruebas originales
con sus dos controles negativos.
Se comprueban también cambios del DAC durante el cálculo y cancelación por
reset o deshabilitación; un tercer negativo detecta el uso indebido de datos
de entrada vivos en vez de los capturados.

## Recursos del bloque aislado

| FPGA y muestreo | Lógica estimada | Multiplicadores |
|---|---:|---:|
'''+''.join(f'| {"Cyclone V" if key.startswith("cv-") else "Cyclone IV"}, {key.split("-")[1]} Hz | {value["logic"]} {"ALM" if key.startswith("cv-") else "LE"} | {value["multipliers"]} {"bloques DSP" if key.startswith("cv-") else "elementos de 9 bits"} |\n' for key,value in area.items())+'''
El multiplicador compartido reduce el uso de bloques DSP respecto a la versión
paralela anterior (15 → 4 en Cyclone V; 59 → 8 elementos de 9 bits en Cyclone IV).
Las funciones son distintas y la nueva versión añade latencia y estados;
estas cifras no equivalen al coste de una tarjeta integrada. No hay fitting,
cierre de temporización ni prueba de placa.

## Siguiente parte pendiente

Faltan el controlador real de base de T1, el transistor y los amplificadores
reales, el potenciómetro y etapa de potencia, el resto de fuentes, AGC y el
muestreo/remuestreo para conectar el conjunto a la tarjeta. El clamp ideal
puede imponer un cambio instantáneo a C51; no se ha medido ese transitorio.

![Mute y carga del acoplamiento](DAC-Mute-Respuesta.png)

Documentación y reproducción: docs/dac-switched.md. Los módulos y resultados
anteriores permanecen intactos. El paquete incluye fuentes propias y evidencia con hashes,
sin firmware, fuentes externas, PDF, ejecutables ni bitstreams.
''',encoding='utf-8')
    result.update(area=area,hdl_regression=hdl,transactions=transactions,evidence_hashes=files,previous_sources_unchanged=True,
        chart_sha256=sha(chart),chart_recipe_sha256=sha(ROOT/'tools/plot_dac_switched.py'),packager_sha256=sha(Path(__file__)))
    (ROOT/'docs/dac-switched-validation.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    paths=[ROOT/name for name in ('README.md','LICENSE','.gitignore')]
    for directory in ('rtl','tests','tools','synth','docs','LICENSES','config'):
        paths.extend(p for p in (ROOT/directory).rglob('*') if p.is_file() and '__pycache__' not in p.parts)
    archive=ROOT/'outputs/snark-barker-fpga-dac-mute.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for file in sorted(paths):
            require(file.suffix.lower() not in ('.hex','.bin','.mem','.exe','.wav','.voc','.s16','.sof','.rbf','.uc','.zip','.pdf'),'excluded '+str(file))
            z.write(file,file.relative_to(ROOT).as_posix())
        z.write(report,report.name);z.write(chart,chart.name)
    with zipfile.ZipFile(archive) as z:require(z.testzip() is None and not any(n.startswith(('reference/','work/','build/')) for n in z.namelist()),'archive integrity and exclusions')
    (ROOT/'outputs/SHA256SUMS-dac-mute.txt').write_text(''.join(f'{sha(p)}  {p.name}\n' for p in (archive,report,chart)),encoding='utf-8')
    print('PASS switched package: exact state traces, independent reference, negatives, synthesis, immutable context and exclusions')
    print(total,'samples;',error*1e6,'uV; archive',archive.stat().st_size,'bytes')
if __name__=='__main__':main()
