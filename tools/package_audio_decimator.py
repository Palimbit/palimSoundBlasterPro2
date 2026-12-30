#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Collect identified FIR, RAM-contract and area evidence; exclude references."""
import json,os,re,shutil,sys,zipfile
from pathlib import Path
from qualify_card import ROOT,sha,require
from audio_decimator_model import emit_coefficients,quantized,BITS

def read(path):return json.loads(path.read_text(encoding='utf-8'))
def check(result):
    for name,digest in result.get('source_hashes',result.get('sources',{})).items():
        require(sha(ROOT/name)==digest,'source '+name)

def plot(result,path):
    os.environ['MPLCONFIGDIR']=str(ROOT/'work/decimator-matplotlib')
    sys.path.insert(0,str(ROOT/'work/plot-deps'))
    import numpy as np
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,(ax,bars)=plt.subplots(2,1,figsize=(11,8),gridspec_kw={'height_ratios':[2,1]},layout='constrained')
    for d in (2,4,8):
        n=262144;response=np.abs(np.fft.rfft(np.array(quantized(d))/(1<<BITS),n))
        ax.plot(np.arange(n//2+1)/n*d,20*np.log10(np.maximum(response,1e-9)),label=f'D={d}: {48*d+1} coeficientes')
    ax.axvspan(0,.375,color='#289c78',alpha=.10,label='Banda de paso')
    ax.axvspan(.5,1,color='#8a84b5',alpha=.10,label='Banda de rechazo')
    ax.axhline(-80,color='gray',ls='--',lw=1)
    ax.set(xlim=(0,1),ylim=(-150,3),xlabel='Frecuencia / tasa de salida',ylabel='Ganancia (dB)',
        title='FIR cuantizado Q30: rechazo mínimo en la rejilla FFT de 87,64 dB')
    ax.grid(alpha=.2);ax.legend(loc='lower left',fontsize=9,ncol=2)
    run=next(r for r in result['runs'] if r['name']=='50000000-192000-48000')
    tones={t['input_hz']:t['db'] for t in run['analysis']['tones']}
    values=[0,tones[26000],tones[47000]]
    bars.barh(['Sin filtro (cálculo ideal)','26 kHz → 22 kHz (RTL)','47 kHz → 1 kHz (RTL)'],values,color=['#9b9b9b','#337ca0','#289c78'])
    for i,v in enumerate(values):bars.text(v+2,i,f'{v:.2f} dB',va='center',fontsize=10)
    bars.set(xlim=(-125,15),xlabel='Ganancia del alias (dB)',title='192 → 48 kHz: tonos de 1 V, reloj de 50 MHz')
    bars.grid(axis='x',alpha=.2)
    fig.suptitle('Antialias de exportación · bloque aislado',fontsize=16)
    fig.savefig(path,dpi=150);plt.close(fig)

def main():
    folder=ROOT/'build/audio-decimator-qualified';result=read(folder/'result.json');check(result)
    require(result['result']=='pass' and read(folder/'inputs.json')['source_hashes']==result['source_hashes'],'functional suite identities')
    require((ROOT/'rtl/analog/sb_audio_decimator_coeffs.svh').read_text(encoding='utf-8')==emit_coefficients(),'reproducible coefficients')
    positives=[r for r in result['runs'] if r['result']=='pass']
    negatives=[r for r in result['runs'] if r['result']=='rejected']
    require(len(positives)==8 and {(r['clock_hz'],r['input_hz'],r['output_hz']) for r in positives}==
        {(c,i,o) for c in (50000000,28125000) for i in (192000,384000) for o in (48000,96000)},'eight nominal combinations')
    require({r['name'] for r in negatives}=={'negative-unfiltered','negative-unmasked-history','negative-phase'},'three specific negative controls')
    evidence=ROOT/'docs/audio-decimator-evidence';evidence.mkdir(exist_ok=True);files={}
    def collect(source,name):
        require(name not in files,'unique evidence name');shutil.copy2(source,evidence/name);files[name]=sha(evidence/name)
    for run in result['runs']:
        path=folder/run['name']
        for name,key in [('inputs.csv','input_trace_sha256'),('outputs.csv','output_trace_sha256'),('simulation.log','log_sha256')]:
            require(sha(path/name)==run[key],'functional evidence '+run['name']+'/'+name)
            collect(path/name,run['name']+'-'+name)
        collect(path/'compile.log',run['name']+'-compile.log')
        if run['result']=='pass':
            require(run['analysis']['exact_integer_match'] and run['analysis']['dc_gain']==1 and run['analysis']['input_samples']==49664,'exact convolution and DC')
        else:
            require(sha(path/'sb_audio_decimator.sv')==run['mutant_sha256'],'mutant identity')
            collect(path/'sb_audio_decimator.sv',run['name']+'-mutant.sv')
            log=(path/'simulation.log').read_text(encoding='utf-8')
            if run['analysis_log_sha256']:
                require(sha(path/'analysis.log')==run['analysis_log_sha256'],'numerical rejection identity')
                log+=(path/'analysis.log').read_text(encoding='utf-8');collect(path/'analysis.log',run['name']+'-analysis.log')
            require(run['assertion'] in log,'specific negative assertion')
    for name in ('result.json','inputs.json'):collect(folder/name,'suite-'+name)
    ram_folder=ROOT/'build/audio-decimator-ram-final';ram=read(ram_folder/'result.json');check(ram)
    require(read(ram_folder/'inputs.json')['source_hashes']==ram['source_hashes'] and ram['result']=='pass','RAM suite identities')
    require(ram['compared_configurations']==6 and ram['reads_per_configuration']==5461,'RAM configuration coverage')
    require(sha(Path(ram['external_model_path']))==ram['external_model_sha256'] and not ram['external_model_distributed'],'read-only vendor model identity')
    require([(r['name'],r['result']) for r in ram['runs']]==[('vendor-equivalence','pass'),('negative-extra-register','rejected')],'RAM latency control')
    for run in ram['runs']:
        path=ram_folder/run['name'];require(sha(path/'simulation.log')==run['log_sha256'],'RAM log identity')
        if run['result']=='rejected':require('vendor RAM one-edge read equivalence' in (path/'simulation.log').read_text(),'RAM specific rejection')
        for name in ('simulation.log','compile.log'):collect(path/name,'ram-'+run['name']+'-'+name)
    for name in ('result.json','inputs.json'):collect(ram_folder/name,'ram-'+name)
    compatibility=ROOT/'build/audio-decimator-ram'
    require('vendor RAM one-edge read equivalence' in (compatibility/'vendor-equivalence/simulation.log').read_text(),'preserved failed Verilator model attempt')
    for name in ('simulation.log','compile.log'):collect(compatibility/'vendor-equivalence'/name,'vendor-verilator-divergence-'+name)
    collect(compatibility/'inputs.json','vendor-verilator-divergence-inputs.json')
    area={};area_folder=ROOT/'build/audio-decimator-area';pre=read(area_folder/'inputs.json');check(pre)
    number=lambda pattern,text:int(re.search(pattern,text).group(1).replace(',',''))
    for target in ('cv','civ'):
        for d in (2,4,8):
            key=f'{target}-{d}';path=area_folder/key;manifest=read(path/'sources.json');check(manifest)
            require(manifest['sources']==pre['source_hashes'] and manifest['decimation']==d and manifest['top']=='sb_audio_decimator','synthesis inputs')
            require(not any(manifest[k] for k in ('fitter_run','timing_closed','board_test')),'area-only scope')
            report=path/'reports/sb_audio_decimator_area.map.rpt';summary=path/'reports/sb_audio_decimator_area.map.summary'
            text=report.read_text();small=summary.read_text();contract=ram['contracts'][key]
            require(sha(report)==contract['report_sha256'] and sha(path/'sources.json')==contract['source_manifest_sha256'],'mapped RAM report identity')
            require('Successful' in small and '276027' not in text,'successful inference without ambiguous RAM warning')
            memory=number(r'Total (?:block )?memory bits\s*:\s*([\d,]+)',small)
            require(memory==4096*d,'two RAM histories')
            logic=number(r'Estimate of Logic utilization \(ALMs needed\)\s*;\s*([\d,]+)',text) if target=='cv' else number(r'Total logic elements\s*:\s*([\d,]+)',small)
            dsp=number(r'Total DSP Blocks\s*:\s*([\d,]+)',small) if target=='cv' else number(r'Embedded Multiplier 9-bit elements\s*:\s*([\d,]+)',small)
            area[key]=dict(logic=logic,registers=number(r'Total registers\s*:\s*([\d,]+)',small),multipliers=dsp,memory_bits=memory,manifest=manifest)
            for name in ('sources.json','quartus.log'):collect(path/name,key+'-'+name)
            for item in (report,summary):collect(item,key+'-'+item.name)
    collect(area_folder/'inputs.json','area-inputs.json')
    hdl_folder=ROOT/'build/hdl-audio-decimator';hdl=read(hdl_folder/'result.json');check(hdl)
    require(hdl['result']=='pass' and len(hdl['tests'])==6 and sum(t['result']=='rejected' for t in hdl['tests'])==2,'original regression and negatives')
    for test in hdl['tests']:collect(hdl_folder/test['name']/'simulation.log','hdl-'+test['name']+'.log')
    collect(hdl_folder/'result.json','hdl.json')
    for name in ('audio-normalize-validation.json','mixer-equiv-validation.json','dac-volume-validation.json','dac-switched-validation.json','card-validation.json','cms-validation.json','opl-validation.json'):
        previous=read(ROOT/'docs'/name);check(previous)
        for measurement in previous.get('area',{}).values():
            if 'manifest' in measurement:check(measurement['manifest'])
    total_in=sum(r['analysis']['input_samples'] for r in positives);total_out=sum(r['analysis']['output_samples'] for r in positives)
    require(total_in==397312 and total_out==111744,'sample totals')
    image=ROOT/'outputs/Audio-Antialias-Respuesta.png';plot(result,image)
    report=ROOT/'outputs/Audio-Antialias-y-Decimacion.md'
    report.write_text('''# Antialias y decimación para la salida FPGA

19 de octubre de 2026. Nuevo FIR estéreo opcional, aislado, que reduce
192/384 kHz a 48/96 kHz con divisores 2, 4 y 8. Conserva tensiones Q28 antes
del normalizador PCM. No representa un componente de la tarjeta original:
evita alias al exportar su modelo a una tasa de audio menor.

Pasan **397.312 entradas y 111.744 salidas**, en ocho combinaciones de tasa
y reloj (50 y 28,125 MHz). Cada salida coincide exactamente con una
convolución entera independiente. Se comprueban continua, impulso, tonos,
canales independientes, ruido determinista, saturación, reset con historial
sucio, cancelación y backpressure. Pasan la regresión original y sus dos
negativos; se detectan también tres fallos deliberados del FIR.

La respuesta de los coeficientes cuantizados tiene un rechazo mínimo de
**87,64 dB en la rejilla FFT ensayada**, con variación menor de 0,001 dB en
paso. En los tonos RTL de rechazo probados, la atenuación es al menos
89,30 dB. A 48 kHz la banda de paso llega a **18 kHz** y la transición ocupa
18–24 kHz; a 96 kHz son 36 kHz y 36–48 kHz. No se afirma respuesta plana
hasta 20 kHz a una salida de 48 kHz.

![Respuesta y alias medidos](Audio-Antialias-Respuesta.png)

La ganancia de continua es exactamente uno. El retardo de grupo del FIR
es 0,5 ms a 48 kHz o 0,25 ms a 96 kHz, más el cálculo de 98/194/386 ciclos
según divisor. Una salida requiere respetar ready en la entrada y atender
valid en la salida. Los extremos numéricos saturan e indican recorte por
canal; no simulan saturación analógica.

## Coste del bloque aislado

| FPGA | Divisor | Lógica estimada | Registros | Multiplicadores | Bits de RAM |
|---|---:|---:|---:|---:|---:|
'''+''.join(f'| {"Cyclone V" if k.startswith("cv-") else "Cyclone IV"} | {k.split("-")[1]} | {v["logic"]} {"ALM" if k.startswith("cv-") else "LE"} | {v["registers"]} | {v["multipliers"]} {"DSP" if k.startswith("cv-") else "elementos de 9 bits"} | {v["memory_bits"]} |\n' for k,v in area.items())+'''
Las cifras proceden de Analysis & Synthesis. No incluyen fitting, cierre
de temporización ni medición de placa. Los bits de RAM son capacidad lógica;
no se afirma una asignación final de bloques físicos.

## Comprobación de RAM

Se inspeccionan las seis configuraciones inferidas: dos historiales por
bloque, dirección/control de lectura registrados y sin registro extra de
salida. El contrato de lectura coincide con el modelo Intel instalado en
Icarus de cuatro estados: 5.461 lecturas por configuración. Añadir un
registro de salida provoca el fallo esperado. No hay colisiones de lectura
y escritura; no se depende de DONT_CARE ni de datos iniciales de RAM.

El intento previo con el modelo Intel en Verilator divergió; su registro
se conserva como evidencia de compatibilidad y no cuenta como aprobado.
El RTL propio se prueba con Verilator; el contrato del modelo Intel, con
Icarus. Esto no es una simulación post-map del bloque completo. El modelo
Intel y las herramientas no se redistribuyen.

## Siguientes pasos

Quedan la conversión de las tasas nativas de OPL2/CMS a la rejilla interna,
la alineación de fuentes y la prueba de la composición completa con mezcla,
acoplamiento y normalización. La escala física absoluta de OPL2/CMS requiere
medidas de referencia. No se ha integrado en MiSTer/otra máquina ni programado
una placa. Esta etapa conserva las composiciones anteriores y los dos caminos
de DSP separados.

Detalles y reproducción: docs/audio-decimator.md. Resultados, hashes y
evidencia: docs/audio-decimator-validation.json y audio-decimator-evidence/.
El paquete excluye reference/, firmware, modelos del fabricante, herramientas
y bitstreams. Se mantienen las licencias de cada composición.
''',encoding='utf-8')
    result.update(area=area,ram_contract=ram,hdl_regression=hdl,total_inputs=total_in,total_outputs=total_out,
        evidence_hashes=files,previous_sources_unchanged=True,documentation_sha256=sha(ROOT/'docs/audio-decimator.md'),
        packager_sha256=sha(Path(__file__)),response_plot_sha256=sha(image))
    (ROOT/'docs/audio-decimator-validation.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    paths=[ROOT/n for n in ('README.md','LICENSE','.gitignore')]
    for directory in ('rtl','tests','tools','synth','docs','LICENSES','config'):
        paths.extend(p for p in (ROOT/directory).rglob('*') if p.is_file() and '__pycache__' not in p.parts)
    archive=ROOT/'outputs/snark-barker-fpga-antialias.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for path in sorted(paths):
            require(path.suffix.lower() not in ('.hex','.bin','.mem','.exe','.wav','.voc','.s16','.sof','.rbf','.uc','.zip','.pdf'),'excluded '+str(path))
            z.write(path,path.relative_to(ROOT).as_posix())
        for path in (report,image):z.write(path,path.name)
    with zipfile.ZipFile(archive) as z:
        require(z.testzip() is None and not any(n.startswith(('reference/','work/','build/')) for n in z.namelist()),'archive integrity and exclusions')
    (ROOT/'outputs/SHA256SUMS-antialias.txt').write_text(''.join(f'{sha(p)}  {p.name}\n' for p in (archive,report,image)),encoding='utf-8')
    print('PASS decimator package: exact traces, negative controls, RAM contract, area, identities and exclusions')
    print(total_in,'input samples;',total_out,'output samples;',archive.stat().st_size,'archive bytes')

if __name__=='__main__':main()
