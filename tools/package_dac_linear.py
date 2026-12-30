#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify local linear-path evidence and package authored sources, no dependencies."""
import json,re,shutil,zipfile
from pathlib import Path
from qualify_card import ROOT,sha,require
from qualify_dac_linear import analyze
from dac_topology import verify
from opl_context import inspect_context

def read(path):return json.loads(path.read_text(encoding='utf-8'))
def check_sources(result):
    for name,digest in result.get('source_hashes',result.get('sources',{})).items():require(sha(ROOT/name)==digest,'source '+name)

def main():
    build=ROOT/'build';folder=build/'dac-linear-qualified';result=read(folder/'result.json');check_sources(result)
    require(result['result']=='pass' and len(result['runs'])==4,'four positive runs')
    require({(r['clock_hz'],r['sample_hz']) for r in result['runs']}=={(c,s) for c in (50000000,28125000) for s in (192000,384000)},'clock/rate matrix')
    require(len(result['negative_controls'])==2 and all(n['result']=='rejected' for n in result['negative_controls']),'negative controls')
    evidence=ROOT/'docs/dac-linear-evidence';evidence.mkdir(exist_ok=True);files={}
    def collect(source,name):
        require(name not in files,'unique name');shutil.copy2(source,evidence/name);files[name]=sha(evidence/name)
    for run in result['runs']:
        path=folder/run['name'];trace=path/'trace.csv';require(sha(trace)==run['trace_sha256'],'trace hash')
        actual=analyze(trace,run['clock_hz'],run['sample_hz'])
        require(json.loads(json.dumps(actual))==run['analysis'],'reanalysis')
        for file in ('trace.csv','simulation.log'):collect(path/file,run['name']+'-'+file)
    for run in result['negative_controls']:
        path=folder/run['name'];require(sha(path/'trace.csv')==run['trace_sha256'],'negative trace hash')
        require(sha(path/'sb_dac_linear.sv')==run['mutant_sha256'],'mutant hash')
        try:analyze(path/'trace.csv',50000000,192000)
        except RuntimeError as error:require(str(error)==run['reason'],'negative reason')
        else:raise RuntimeError('negative now passes')
        collect(path/'simulation.log',run['name']+'.log')
    collect(folder/'result.json','suite.json')
    hdl_folder=build/'hdl-dac-linear';hdl=read(hdl_folder/'result.json');check_sources(hdl)
    require(len(hdl['tests'])==6 and sum(t['result']=='rejected' for t in hdl['tests'])==2,'original regressions')
    for test in hdl['tests']:collect(hdl_folder/test['name']/'simulation.log','hdl-'+test['name']+'.log')
    collect(hdl_folder/'result.json','hdl.json');area={}
    number=lambda pattern,text:int(re.search(pattern,text).group(1).replace(',',''))
    for target in ('cv','civ'):
        for rate in (192000,384000):
            name=f'{target}-{rate}';path=build/'dac-linear-area'/name;manifest=read(path/'source_manifest.json');check_sources(manifest)
            require(manifest['top']=='sb_dac_linear' and manifest['sample_hz']==rate,'synthesis top/rate')
            require(not manifest['fitter_run'] and not manifest['timing_closed'] and not manifest['firmware_used'],'synthesis scope')
            report=(path/'reports/sb_dac_linear_area.map.rpt').read_text();summary=(path/'reports/sb_dac_linear_area.map.summary').read_text()
            require('Successful' in summary and '276027' not in report,'synthesis success without ambiguous RAM')
            logic=number(r'Estimate of Logic utilization \(ALMs needed\)\s*;\s*([\d,]+)',report) if target=='cv' else number(r'Total logic elements\s*:\s*([\d,]+)',summary)
            dsps=number(r'Total DSP Blocks\s*:\s*([\d,]+)',summary) if target=='cv' else number(r'Embedded Multiplier 9-bit elements\s*:\s*([\d,]+)',summary)
            area[name]=dict(logic=logic,unit='estimated ALM' if target=='cv' else 'LE',registers=number(r'Total registers\s*:\s*([\d,]+)',summary),
                multipliers=dsps,multiplier_unit='DSP blocks' if target=='cv' else '9-bit elements',manifest=manifest)
            for file in ('source_manifest.json','quartus.log'):collect(path/file,name+'-'+file)
            for file in ('sb_dac_linear_area.map.summary','sb_dac_linear_area.map.rpt'):collect(path/'reports'/file,name+'-'+file)
    topology=verify()
    # Every previous measured production source still has its recorded bytes.
    for name in ('card-validation.json','cms-validation.json','opl-validation.json'):check_sources(read(ROOT/'docs'/name))
    prior=read(ROOT/'docs/envelopes-validation.json')
    for name,digest in prior['envelopes']['corrected']['sources'].items():require(sha(name)==digest,'prior envelope source')
    for measurement in prior['area'].values():check_sources(measurement['manifest'])
    old_context=prior['opl_regression']['context']
    _,context=inspect_context()
    require(context==old_context,'pinned external OPL context unchanged')
    datasheet=ROOT/'work/analog-research/dac0808.pdf';require(datasheet.read_bytes().startswith(b'%PDF-'),'consulted PDF present')
    plot=ROOT/'outputs/DAC-Respuesta.png';require(plot.exists(),'generate response chart before packaging')
    max_error=max(max(r['analysis']['max_float_error_volts']) for r in result['runs'])
    error_text=f'{max_error*1000:.3f}'.replace('.',',')
    report=ROOT/'outputs/DAC-Filtro-Lineal.md'
    report.write_text(f'''# DAC y filtro lineal ejecutables

18 de octubre de 2026. Hay un nuevo bloque opcional que calcula la escala
nominal del DAC de ocho bits, el filtro de salida y la rama DSP del mezclador.
Conserva tensión y polaridad en dos puntos del circuito, antes del acoplamiento
de salida. Está separado de la tarjeta actual y todavía no sustituye su audio.

Pasan **811.008 muestras** en cuatro combinaciones: muestreo de 192/384 kHz
y reloj de 50/28,125 MHz. Incluyen todos los códigos, impulso, escalón, siete
tonos, datos pseudoaleatorios, reset, deshabilitación y conservación de salida.
El error máximo frente al modelo discreto en voltios es **{error_text} mV**;
hay coincidencia exacta con el modelo de aritmética entera. También se mide
por separado la diferencia de la aproximación digital frente al circuito ideal.
En concreto, a 18 kHz es −0,671 dB con muestreo de 192 kHz y −0,165 dB con
384 kHz. Estos resultados son de modelos ideales; falta medir hardware real.

Se detectan dos errores introducidos a propósito: filtro eliminado y polaridad
del mezclador invertida. Pasa además la regresión original con sus dos negativos.
Se verifican once grupos de conexiones del esquema y sus valores en la BOM.
La referencia Snark Barker, JT8051, CMS y el contexto de OPL2 permanecen intactos.

## Coste estimado del bloque aislado

| FPGA y muestreo | Lógica | Multiplicadores |
|---|---:|---:|
'''+''.join(f'| {"Cyclone V" if n.startswith("cv-") else "Cyclone IV"}, {n.split("-")[1]} Hz | {v["logic"]} {"ALM estimadas" if n.startswith("cv-") else "LE"} | {v["multipliers"]} {"bloques DSP" if n.startswith("cv-") else "elementos de 9 bits"} |\n' for n,v in area.items())+'''
La aritmética paralela tiene un coste considerable y está pendiente de
optimización. Estas cifras no son el total de la tarjeta ni una predicción
de fitting o frecuencia alcanzable. No se ha programado una placa.

## Lo que falta

Conectar este modelo requiere resolver el muestreo de los cambios reales del
DAC y el remuestreo de las demás fuentes. Siguen pendientes mute físico,
acoplamiento, volumen, amplificación, límites de los componentes y AGC.
La salida continua conserva su sesgo; no debe conectarse directamente como
PCM de 16 bits. Falta el contraste con hardware físico.

![Respuesta calculada y simulada](DAC-Respuesta.png)

Detalles técnicos y reproducción en docs/dac-linear.md. El paquete contiene
código propio y evidencia con hashes; excluye firmware, fuentes externas,
PDF de terceros, ejecutables y bitstreams.
''',encoding='utf-8')
    result.update(area=area,topology=topology,hdl_regression=hdl,evidence_hashes=files,previous_sources_unchanged=True,
        datasheet=dict(url='https://www.ti.com/lit/ds/symlink/dac0808.pdf',sha256=sha(datasheet),figure=1),
        chart_sha256=sha(plot),chart_recipe_sha256=sha(ROOT/'tools/plot_dac_linear.py'),packager_sha256=sha(Path(__file__)))
    (ROOT/'docs/dac-linear-validation.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    paths=[ROOT/name for name in ('README.md','LICENSE','.gitignore')]
    for folder in ('rtl','tests','tools','synth','docs','LICENSES','config'):
        paths.extend(p for p in (ROOT/folder).rglob('*') if p.is_file() and '__pycache__' not in p.parts)
    archive=ROOT/'outputs/snark-barker-fpga-dac-lineal.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for file in sorted(paths):
            require(file.suffix.lower() not in ('.hex','.bin','.mem','.exe','.wav','.voc','.s16','.sof','.rbf','.uc','.zip','.pdf'),'excluded file '+str(file))
            z.write(file,file.relative_to(ROOT).as_posix())
        z.write(report,'DAC-Filtro-Lineal.md');z.write(plot,plot.name)
    with zipfile.ZipFile(archive) as z:
        require(z.testzip() is None,'archive integrity');require(not any(n.startswith(('reference/','work/','build/')) for n in z.namelist()),'dependencies excluded')
    (ROOT/'outputs/SHA256SUMS-dac-lineal.txt').write_text(''.join(f'{sha(p)}  {p.name}\n' for p in [archive,report,plot]),encoding='utf-8')
    print('PASS: voltage reference, exact integer model, negative controls, topology, regressions, synthesis and exclusions')
    print(json.dumps({n:{k:v for k,v in data.items() if k!='manifest'} for n,data in area.items()}));print(archive.name,archive.stat().st_size)
if __name__=='__main__':main()
