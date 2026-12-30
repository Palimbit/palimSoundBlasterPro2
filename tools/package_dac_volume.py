#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Package authored loaded-volume implementation and hash-identified evidence."""
import json,re,shutil,zipfile
from pathlib import Path
from qualify_card import ROOT,sha,require
from volume_reference import verify_reference
from dac_volume_model import emit_coefficients

def read(path):return json.loads(path.read_text(encoding='utf-8'))
def check(result):
    for name,digest in result.get('source_hashes',result.get('sources',{})).items():require(sha(ROOT/name)==digest,'source '+name)

def main():
    folder=ROOT/'build/dac-volume-final';result=read(folder/'result.json');check(result)
    require(read(folder/'input_manifest.json')['source_hashes']==result['source_hashes'],'pre-compilation identities')
    require(result['result']=='pass' and {(r['clock_hz'],r['sample_hz']) for r in result['runs']}=={(c,r) for c in (50000000,28125000) for r in (192000,384000)},'full positive matrix')
    require({n['name'] for n in result['negative_controls']}=={'negative-live-volume','negative-clear-c1','negative-ignore-volume'} and all(n['result']=='rejected' for n in result['negative_controls']),'negative matrix')
    require(verify_reference()==result['reference'],'reference topology and independent numerical checks')
    require((ROOT/'rtl/analog/sb_dac_volume_coeffs.svh').read_text(encoding='utf-8')==emit_coefficients(),'coefficient provenance')
    evidence=ROOT/'docs/dac-volume-evidence';evidence.mkdir(exist_ok=True);files={}
    def collect(source,name):
        require(name not in files,'unique evidence name');shutil.copy2(source,evidence/name);files[name]=sha(evidence/name)
    for run in result['runs']:
        path=folder/run['name'];require(sha(path/'trace.csv')==run['trace_sha256'],'qualified trace identity')
        require(max(run['analysis']['max_float_error_volts'])<.002,'numerical precision')
        for name in ('trace.csv','simulation.log','compile.log'):collect(path/name,run['name']+'-'+name)
    for run in result['negative_controls']:
        path=folder/run['name'];require(sha(path/'sb_dac_volume.sv')==run['mutant_sha256'],'mutant identity')
        require(sha(path/'simulation.log')==run['log_sha256'],'negative simulation log')
        if run['analysis_log_sha256']:
            require(sha(path/'analysis.log')==run['analysis_log_sha256'],'negative analysis log');collect(path/'analysis.log',run['name']+'-analysis.log')
            log=path/'analysis.log'
        else:log=path/'simulation.log'
        require(run['assertion'] in log.read_text(encoding='utf-8'),'specific negative cause')
        collect(path/'simulation.log',run['name']+'.log')
    collect(folder/'result.json','suite.json');collect(folder/'input_manifest.json','inputs.json')
    hdl_folder=ROOT/'build/hdl-dac-volume';hdl=read(hdl_folder/'result.json');check(hdl)
    require(len(hdl['tests'])==6 and sum(t['result']=='rejected' for t in hdl['tests'])==2,'required original regression')
    for test in hdl['tests']:collect(hdl_folder/test['name']/'simulation.log','hdl-'+test['name']+'.log')
    collect(hdl_folder/'result.json','hdl.json');area={}
    number=lambda pattern,text:int(re.search(pattern,text).group(1).replace(',',''))
    for target in ('cv','civ'):
        for rate in (192000,384000):
            name=f'{target}-{rate}';path=ROOT/'build/dac-volume-area'/name;manifest=read(path/'source_manifest.json');check(manifest)
            require(manifest['top']=='sb_dac_volume' and manifest['sample_hz']==rate,'area target and rate')
            require(manifest['sources']==read(ROOT/'build/dac-volume-area/input_manifest.json')['source_hashes'],'area inputs before synthesis')
            require(not manifest['fitter_run'] and not manifest['timing_closed'] and not manifest['board_test'],'area-only scope')
            summary=(path/'reports/sb_dac_volume_area.map.summary').read_text();report=(path/'reports/sb_dac_volume_area.map.rpt').read_text()
            require('Successful' in summary and '276027' not in report,'successful synthesis without ambiguous RAM')
            logic=number(r'Estimate of Logic utilization \(ALMs needed\)\s*;\s*([\d,]+)',report) if target=='cv' else number(r'Total logic elements\s*:\s*([\d,]+)',summary)
            dsp=number(r'Total DSP Blocks\s*:\s*([\d,]+)',summary) if target=='cv' else number(r'Embedded Multiplier 9-bit elements\s*:\s*([\d,]+)',summary)
            memory=number(r'Total (?:block )?memory bits\s*:\s*([\d,]+)',summary)
            require(memory==0 and dsp==(4 if target=='cv' else 8),'shared multiplier and no RAM')
            area[name]=dict(logic=logic,registers=number(r'Total registers\s*:\s*([\d,]+)',summary),multipliers=dsp,memory_bits=memory,manifest=manifest)
            for name2 in ('source_manifest.json','quartus.log'):collect(path/name2,name+'-'+name2)
            for name2 in ('sb_dac_volume_area.map.rpt','sb_dac_volume_area.map.summary'):collect(path/'reports'/name2,name+'-'+name2)
    collect(ROOT/'build/dac-volume-area/input_manifest.json','area-inputs.json')
    # Previous measurements stay attached to the exact sources that produced them.
    for name in ('dac-switched-validation.json','dac-linear-validation.json','card-validation.json','cms-validation.json','opl-validation.json'):
        previous=read(ROOT/'docs'/name);check(previous)
        for measurement in previous.get('area',{}).values():
            if 'manifest' in measurement:check(measurement['manifest'])
    total=sum(r['analysis']['samples'] for r in result['runs']);error=max(max(r['analysis']['max_float_error_volts']) for r in result['runs'])
    chart=ROOT/'outputs/DAC-Volumen-Respuesta.png';require(chart.exists(),'response chart')
    report=ROOT/'outputs/DAC-Volumen-y-Entrada.md'
    report.write_text(f'''# Volumen y entrada de la etapa de potencia

19 de octubre de 2026. El nuevo bloque opcional añade el potenciómetro cargado
y su condensador C1 hasta la entrada del TEA2025B. Mantiene los estados al
cambiar el volumen y usa un único multiplicador compartido. **Sigue aislado
de la tarjeta digital y no reproduce aún el amplificador de potencia.**

Se han comprobado conexiones y valores contra el esquema, BOM y PCB fijados.
El potenciómetro se interpreta nominalmente como 10 kΩ; falta confirmar
visualmente la fila de catálogo y calibrar la curva angular. Se usa la
[impedancia típica de entrada de 30 kΩ de ST](https://www.st.com/resource/en/datasheet/tea2025.pdf).
Los cuatro ajustes son fracciones resistivas (0, 1/4, 1/2 y 1), no porcentajes
de giro del mando. La carga de entrada es una aproximación de pequeña señal.

Pasan **{total:,} muestras** a 50 y 28,125 MHz, con muestreo de 192/384 kHz.
Cada estado coincide exactamente con el cálculo entero; el error numérico
máximo frente al modelo en voltios es **{error*1e6:.2f} µV**. Esa precisión
no mide fidelidad contra una tarjeta real. Las ecuaciones se contrastan también
con autovalores y divisores de impedancia independientes.

Al llevar el cursor a masa, C1 conserva su carga y produce una descarga con
constante nominal de 0,3 s. Se rechazan tres errores deliberados: tomar el
volumen de entradas cambiantes durante el cálculo, borrar C1 e ignorar el
ajuste de volumen. Pasan reset, cancelación, overrun y la batería original
con sus dos controles negativos.

## Área estimada del bloque aislado

| FPGA y muestreo | Lógica | Registros | Multiplicadores |
|---|---:|---:|---:|
'''+''.join(f'| {"Cyclone V" if key.startswith("cv-") else "Cyclone IV"}, {key.split("-")[1]} Hz | {value["logic"]} {"ALM" if key.startswith("cv-") else "LE"} | {value["registers"]} | {value["multipliers"]} {"DSP" if key.startswith("cv-") else "elementos de 9 bits"} |\n' for key,value in area.items())+'''
Sin RAM. Son resultados de Analysis & Synthesis: no hay fitting, cierre de
temporización ni prueba de placa. La captura requiere 51 ciclos entre muestras;
la combinación de reloj y muestreo más exigente probada ofrece al menos 73.

![Respuesta y descarga de C1](DAC-Volumen-Respuesta.png)

El siguiente tramo es la red real de realimentación y salida del TEA2025B.
También quedan otros recorridos de audio, transistor de mute, tolerancias y
remuestreo antes de conectar el modelo al conjunto. La documentación técnica,
recetas y hashes están en docs/dac-volume.md y dac-volume-validation.json.
El paquete contiene fuentes propias y evidencia; no contiene firmware,
documentos externos, ejecutables, bitstreams ni la carpeta reference/.
''',encoding='utf-8')
    result.update(area=area,hdl_regression=hdl,evidence_hashes=files,previous_sources_unchanged=True,
        parameters=read(ROOT/'docs/dac-volume-sources.json'),chart_sha256=sha(chart),chart_recipe_sha256=sha(ROOT/'tools/plot_dac_volume.py'),
        documentation_hashes={p.relative_to(ROOT).as_posix():sha(p) for p in (ROOT/'docs/dac-volume.md',ROOT/'docs/dac-volume-sources.json')},packager_sha256=sha(Path(__file__)))
    (ROOT/'docs/dac-volume-validation.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    paths=[ROOT/name for name in ('README.md','LICENSE','.gitignore')]
    for directory in ('rtl','tests','tools','synth','docs','LICENSES','config'):
        paths.extend(p for p in (ROOT/directory).rglob('*') if p.is_file() and '__pycache__' not in p.parts)
    archive=ROOT/'outputs/snark-barker-fpga-volumen.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for path in sorted(paths):
            require(path.suffix.lower() not in ('.hex','.bin','.mem','.exe','.wav','.voc','.s16','.sof','.rbf','.uc','.zip','.pdf'),'excluded '+str(path))
            z.write(path,path.relative_to(ROOT).as_posix())
        z.write(report,report.name);z.write(chart,chart.name)
    with zipfile.ZipFile(archive) as z:require(z.testzip() is None and not any(n.startswith(('reference/','work/','build/')) for n in z.namelist()),'archive integrity and exclusions')
    (ROOT/'outputs/SHA256SUMS-volumen.txt').write_text(''.join(f'{sha(p)}  {p.name}\n' for p in (archive,report,chart)),encoding='utf-8')
    print('PASS volume package: source hashes, numerical reference, traces, negatives, area and exclusions')
    print(total,'samples;',error*1e6,'uV; archive',archive.stat().st_size,'bytes')
if __name__=='__main__':main()
