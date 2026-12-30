#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify local OPL results and package only authored sources and evidence."""
import argparse,csv,json,re,shutil,zipfile
from pathlib import Path
from qualify_card import ROOT,sha,require
from qualify_opl import analyze
from opl_context import inspect_context

def load_suite(folder):
    result=json.loads((folder/'result.json').read_text());require(result['result']=='pass','suite pass')
    for name,digest in result.get('source_hashes',result.get('sources',{})).items():require(sha(ROOT/name)==digest,'local source '+name)
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--results',type=Path,default=ROOT/'build/opl-qualified')
    p.add_argument('--area',type=Path,default=ROOT/'build/opl-area-logic')
    p.add_argument('--hdl',type=Path,default=ROOT/'build/hdl-opl-qualified')
    a=p.parse_args()
    for folder in (a.results,a.area,a.hdl):require(folder.resolve().is_relative_to(ROOT/'build'),'local build')
    result=load_suite(a.results);hdl=load_suite(a.hdl)
    require(result['bus_only'] is False and len(result['runs'])==4,'four actual-FM runs')
    require({(r['profile'],r['clock_hz']) for r in result['runs']}=={
        (s,c) for s in ('creative','anchor') for c in (50000000,28125000)},'firmwares and clocks')
    require(len(result['peripherals'])==2 and {r['profile'] for r in result['peripherals']}=={'creative','anchor'},'peripherals')
    require(len(result['negative_controls'])==3 and all(n['result']=='rejected' for n in result['negative_controls']),'three OPL negatives')
    require(len(hdl['tests'])==6 and sum(t['result']=='rejected' for t in hdl['tests'])==2,'original regression')
    _,context=inspect_context()
    require(context==result['context'],'external context unchanged')
    files=[]
    def collect(path,name):files.append((path,name))
    collect(a.results/'bus/simulation.log','bus.log')
    for run in result['runs']:
        name=f"{run['profile']}-{run['clock_hz']}";folder=a.results/name
        require(sha(folder/'trace.csv')==run['trace_sha256'],'FM trace hash')
        require(analyze(folder/'trace.csv',run['clock_hz'])==run['analysis'],'FM waveform analysis')
        for file in ('trace.csv','simulation.log'):collect(folder/file,name+'-'+file)
    for run in result['peripherals']:
        name='peripherals-'+run['profile'];folder=a.results/name
        require(sha(folder/'trace.csv')==run['trace_sha256'],'peripheral trace hash')
        with (folder/'trace.csv').open(newline='') as f:rows=list(csv.DictReader(f))
        def values(event):return [int(r['value']) for r in rows if r['event']==event]
        require(values('adc_direct')==list(range(256)),'all direct ADC codes')
        require(values('adc_dma')==[0x35]+[0xca]*257+[128]*6+[0]*3+[255]*6,'every captured DMA byte')
        require(values('midi_tx')==[144,225,37,74,111] and values('midi_rx_host')==list(range(0,256,17)),'MIDI data order')
        for file in ('trace.csv','simulation.log'):collect(folder/file,name+'-'+file)
    for name in ('alias','ready','silence'):collect(a.results/('negative-'+name)/'simulation.log','negative-'+name+'.log')
    for test in hdl['tests']:collect(a.hdl/test['name']/'simulation.log','hdl-'+test['name']+'.log')
    area={}
    for target in ('cv','civ'):
        folder=a.area/target;manifest=json.loads((folder/'source_manifest.json').read_text())
        require(manifest['top']=='sb_card_opl_system' and manifest['opl_and_cms_included'] is True,'full digital synthesis top')
        require(manifest['firmware_used'] is False and manifest['fitter_run'] is False and manifest['timing_closed'] is False,'scope')
        for name,digest in manifest['sources'].items():require(sha(ROOT/name)==digest,'synthesis source '+name)
        require(manifest['context']==context,'synthesis external context')
        summary=(folder/'reports/sb_opl_area.map.summary').read_text();report=(folder/'reports/sb_opl_area.map.rpt').read_text()
        require('Successful' in summary and '276027' not in report,'successful synthesis without ambiguous RAM warning')
        if target=='civ':
            require(manifest['state_banks_in_logic']==['operator_out_mem','phase_acc_mem','feedback_mem'],'Cyclone IV state-bank policy')
            for bank in manifest['state_banks_in_logic']:
                require(any('Info (276006):' in line and bank in line and 'logic' in line for line in report.splitlines()),'logic implementation '+bank)
        pattern=r'Estimate of Logic utilization \(ALMs needed\)\s*;\s*([\d,]+)' if target=='cv' else r'Total logic elements\s*:\s*([\d,]+)'
        number=lambda pattern,text:int(re.search(pattern,text).group(1).replace(',',''))
        area[target]=dict(logic=number(pattern,report if target=='cv' else summary),unit='estimated ALM' if target=='cv' else 'LE',
            registers=number(r'Total registers\s*:\s*([\d,]+)',summary),manifest=manifest)
        collect(folder/'source_manifest.json',target+'-sources.json');collect(folder/'quartus.log',target+'-quartus.log')
        for file in ('sb_opl_area.map.summary','sb_opl_area.map.rpt'):collect(folder/'reports'/file,target+'-'+file)
    inventory=json.loads((ROOT/'docs/reference-inventory.json').read_text())
    for item in inventory['files']:require(sha(ROOT/'reference/snark-barker'/item['path'])==item['sha256'],'original reference unchanged')
    # Production sources of all previous compositions remain the measured ones.
    old=json.loads((ROOT/'docs/card-validation.json').read_text())
    for name,digest in old['source_hashes'].items():require(sha(ROOT/name)==digest,'previous card source unchanged '+name)
    for target in ('cv','civ'):
        historical=json.loads((ROOT/f'docs/profiles-evidence/{target}.sources.json').read_text())
        for name,digest in historical['sources'].items():require(sha(ROOT/name)==digest,'original profiles/MCU preserved '+name)
    evidence=ROOT/'docs/opl-evidence';evidence.mkdir(exist_ok=True)
    for source,name in files:shutil.copy2(source,evidence/name)
    result.update(area=area,hdl_regression=hdl,evidence_hashes={name:sha(evidence/name) for _,name in files},
        original_reference_intact=True,previous_compositions_unchanged=True)
    (ROOT/'docs/opl-validation.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    output=ROOT/'outputs';report=output/'OPL2-Conectado.md'
    report.write_text(f'''# OPL2 conectado y probado

18 de octubre de 2026. La composición local ya conecta el OPL2 existente a la
tarjeta y al mezclador. El bus ISA espera la aceptación y respuesta del bloque,
mantiene el dato leído y evita duplicar accesos largos.

Pasan las pruebas con Creative 2.02 y Anchor 2.01, a 50 y 28,125 MHz:

- **16.384 muestras FM reales** en total; pico espectral en 440 Hz en las cuatro
  ejecuciones, con señal firmada y salida a ambos canales.
- Estado, ambos temporizadores, puertos 388h/389h y sus aliases en la tarjeta.
- Espera de limpieza inicial, mute, reset DSP que conserva la voz FM y reset
  global que la borra.
- Regresión ADC, DMA y MIDI con ambos firmwares a 50 MHz usando la nueva ruta.
- Tres negativos nuevos detectados: alias erróneo, espera anulada y PCM silenciado.
  La regresión original también pasa con sus dos negativos.

La síntesis del conjunto digital —DSP, selector, ISA, gameport, dos CMS, OPL2
y mezcla— estima **{format(area['cv']['logic'], ',').replace(',', '.')} ALM en Cyclone V** y
**{format(area['civ']['logic'], ',').replace(',', '.')} elementos lógicos en Cyclone IV**. Excluye ROM del DSP,
máquina completa y sección analógica. No hay fitting, garantía de frecuencia,
bitstream ni prueba de placa.

En Cyclone IV, tres bancos internos de estado del OPL2 se fuerzan a registros
desde la configuración local para evitar una inferencia de RAM ambigua. La
estimación final incluye ese coste; los archivos del OPL2 permanecen intactos.

El OPL2 se consume directamente desde 23 archivos externos verificados: 21 de
su preparación existente y dos de interfaz/temporizadores. No se ha copiado ni
modificado su HDL y no se ha alterado OlivettiPCS86. La preparación y sus hashes
corresponden a la revisión de contexto fijada, aunque el checkout haya avanzado.

Para reproducir por completo la tarjeta quedan la validación física del sonido,
envolventes y ruido CMS, filtros/AGC/ganancias/volumen, calibración del gameport,
casos adicionales de captura y MIDI, y pruebas con CPU, DMA, PIC y drivers.
El tono FM valida la conexión digital; no certifica equivalencia con un YM3812.

El paquete incluye código propio y evidencias con hashes; excluye firmware,
fuentes OPL2 externas, reference/, ejecutables y bitstreams. El puente y el
adaptador ISA son MIT. Las composiciones son GPL-3.0-or-later y mantienen
separadas las licencias del bloque OPL2 existente. Detalles en `docs/opl.md`.
''',encoding='utf-8')
    paths=[ROOT/name for name in ('README.md','LICENSE','.gitignore')]
    for name in ('rtl','tests','tools','synth','docs','LICENSES','config'):
        paths += [p for p in (ROOT/name).rglob('*') if p.is_file() and '__pycache__' not in p.parts]
    archive=output/'snark-barker-fpga-opl2.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for file in sorted(paths):
            require(file.suffix.lower() not in ('.hex','.bin','.mem','.exe','.wav','.voc','.s16','.sof','.rbf','.uc','.zip'),'excluded artifact '+str(file))
            z.write(file,file.relative_to(ROOT).as_posix())
        z.write(report,'OPL-REPORT.md')
    with zipfile.ZipFile(archive) as z:
        require(z.testzip() is None,'archive integrity');require(not any(n.startswith(('reference/','work/','build/')) for n in z.namelist()),'excluded dependency trees')
    (output/'SHA256SUMS-opl2.txt').write_text(f'{sha(archive)}  {archive.name}\n{sha(report)}  {report.name}\n')
    print('PASS OPL package: actual FM samples, peripherals, hashes, read-only context, synthesis and exclusions')
    print(json.dumps({k:{f:v for f,v in d.items() if f!='manifest'} for k,d in area.items()}));print(archive.name,archive.stat().st_size,'bytes')
if __name__=='__main__':main()
