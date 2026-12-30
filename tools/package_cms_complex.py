#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Deliver expanded CMS coverage without changing previously measured RTL."""
import bisect,json,os,shutil,sys,zipfile
from pathlib import Path
from qualify_card import ROOT,sha,require
from qualify_audio_aperture import rows

def read(path):return json.loads(path.read_text(encoding='utf-8'))
def check(result):
    for name,digest in result.get('source_hashes',result.get('sources',{})).items():require(sha(ROOT/name)==digest,'source '+name)

def plot(result,path):
    os.environ['MPLCONFIGDIR']=str(ROOT/'work/cms-complex-matplotlib');sys.path.insert(0,str(ROOT/'work/plot-deps'))
    import numpy as np
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    stages=['single-tone','twelve-tones','noise-0','noise-1','noise-2','noise-3','tone-and-noise','live-registers','mute-decay','resume']
    labels=['1 voz','12 voces','Ruido 0','Ruido 1','Ruido 2','Ruido 3','Tono +\nruido','Registros','Mute','Reanudar']
    positive=[r for r in result['runs'] if r['result']=='pass'];fig,(ax,tail)=plt.subplots(2,1,figsize=(12,8),layout='constrained')
    for run,marker in zip(positive,('o','s','^','x')):
        values=[max(run['analysis']['stages'][s]['band_error_db_one_chip_dc_span']) for s in stages]
        ax.plot(range(10),values,marker=marker,label=f'{run["clock_hz"]/1e6:g} MHz / {run["rate"]//1000} kHz',lw=1)
    ax.axhline(-80,color='gray',ls='--',lw=1);ax.set(xticks=range(10),xticklabels=labels,ylim=(-150,-78),
        ylabel='RMS del error en bins 20 Hz–18 kHz (dB)',title='Comparación con la misma red continua, peor canal de cada etapa')
    ax.grid(alpha=.2);ax.legend(ncol=2,fontsize=9)
    folder=ROOT/'build/cms-complex-qualified/50000000-384000';marks=rows(folder/'markers.csv');trace=rows(folder/'trace.csv');events=rows(folder/'events.csv')
    start=next(r['cycle'] for r in marks if r['stage']==8);stop=next(r['cycle'] for r in marks if r['stage']==9);clock=50000000
    selected=[r for r in trace if start<=r['cycle']-25<min(stop,start+clock//5000)]
    starts=[r['cycle'] for r in events];time=[(r['cycle']-25-start)/clock*1e6 for r in selected]
    source=[events[bisect.bisect_right(starts,r['cycle']-25)-1]['left']/(1<<28) for r in selected]
    tail.plot(time,[r['left']/(1<<28) for r in selected],label='Contribución CMS izquierda: RTL',color='#198f7a',lw=2)
    tail.plot(time,source,label='Fuente izquierda observada',color='#8a8a8a',ls='--')
    tail.set(xlabel='Tiempo desde la orden de mute (µs)',ylabel='Voltios equivalentes de ensayo',title='Mute sin reiniciar el filtro: la carga se disipa')
    tail.legend(fontsize=9);tail.grid(alpha=.2)
    fig.suptitle('Dos CMS · ruido, doce voces y registros en marcha',fontsize=16)
    fig.supxlabel('Referencia dB: ganancia DC × 1 V equivalente de un chip completo; no dBFS ni SNR físico.\nRMS estimado con Hann y longitudes finitas; la resolución de cada etapa consta en la evidencia.',fontsize=9)
    fig.savefig(path,dpi=150);plt.close(fig)

def main():
    folder=ROOT/'build/cms-complex-qualified';result=read(folder/'result.json');check(result)
    require(result['result']=='pass' and result['source_hashes']==read(folder/'inputs.json')['source_hashes'],'identified pre-compilation sources')
    require(not result['rtl_changed'] and not result['area_rerun'] and not result['board_test'],'test-only scope')
    positive=[r for r in result['runs'] if r['result']=='pass'];negative=[r for r in result['runs'] if r['result']=='rejected']
    require(len(positive)==4 and {(r['clock_hz'],r['rate']) for r in positive}=={(c,r) for c in (50000000,28125000) for r in (192000,384000)},'four configurations')
    require({r['name'] for r in negative}=={'negative-stereo-fold','negative-reset-on-write','negative-comparator'},'three negative controls')
    evidence=ROOT/'docs/cms-complex-evidence';evidence.mkdir(exist_ok=True);files={}
    def collect(source,name):
        require(name not in files,'unique evidence');shutil.copy2(source,evidence/name);files[name]=sha(evidence/name)
    for run in result['runs']:
        path=folder/run['name']
        for name,digest in run['artifact_hashes'].items():
            require(sha(path/name)==digest,'artifact '+run['name']+'/'+name);collect(path/name,run['name']+'-'+name)
        if run['result']=='pass':
            analysis=run['analysis'];require(analysis['exact_mean'] and analysis['exact_six_states'] and analysis['exact_source_mapping'],'all exact comparisons')
            require(len(analysis['stages'])==10 and analysis['register_writes']==1048 and analysis['band_error_below_minus80'],'coverage and declared band metric')
        else:
            log=(path/('analysis.log' if (path/'analysis.log').exists() else 'simulation.log')).read_text();require(run['assertion'] in log,'specific rejection')
    for name in ('inputs.json','result.json'):collect(folder/name,'suite-'+name)
    original=read(ROOT/'docs/cms-prefilter-validation.json');check(original)
    for item in original['area'].values():check(item['manifest'])
    for name in ('cms-alias-validation.json','audio-aperture-validation.json','audio-decimator-validation.json','audio-normalize-validation.json','mixer-equiv-validation.json','dac-volume-validation.json','dac-switched-validation.json','opl-validation.json','cms-validation.json','card-validation.json'):
        old=read(ROOT/'docs'/name);check(old)
        for item in old.get('area',{}).values():
            if 'manifest' in item:check(item['manifest'])
    inventory=read(ROOT/'docs/reference-inventory.json');require(len(inventory['files'])==53,'inventory count')
    for item in inventory['files']:require(sha(ROOT/'reference/snark-barker'/item['path'])==item['sha256'],'reference byte identity')
    hdl_folder=ROOT/'build/hdl-cms-complex';hdl=read(hdl_folder/'result.json');check(hdl)
    require(hdl['result']=='pass' and len(hdl['tests'])==6 and sum(t['result']=='rejected' for t in hdl['tests'])==2,'original regression')
    for test in hdl['tests']:collect(hdl_folder/test['name']/'simulation.log','hdl-'+test['name']+'.log')
    collect(hdl_folder/'result.json','hdl.json')
    total=sum(r['analysis']['output_samples'] for r in positive);fast_total=sum(r['analysis']['fast_samples'] for r in positive)
    require(total==111644 and fast_total==669832,'complete sample totals')
    writes=sum(r['analysis']['register_writes'] for r in positive);require(writes==4192,'all register stimuli')
    worst=max(r['analysis']['worst_stage_band_error_db'] for r in positive)
    image=ROOT/'outputs/CMS-Ruido-Voces-y-Mute.png';plot(result,image)
    report=ROOT/'outputs/CMS-Ruido-y-Registros.md'
    report.write_text(f'''# CMS rápido: dos chips, ruido y registros

20 de octubre de 2026. La rama rápida existente pasa una ampliación con los dos
CMS sin modificar: doce voces programadas, cuatro modos de ruido, tono y ruido
combinados, cambios de registros, mute y reanudación. **No cambia el RTL ni su
ocupación medida.**

Pasan **{total:,} salidas y {fast_total:,} ventanas internas estéreo**, con
comparación exacta de las medias, los seis estados y la separación de canales.
Se ejecutan ambos relojes y ambas tasas de salida, con **{writes:,} escrituras
de registro** en total. Cada recorrido tiene diez escenarios y 128 grupos de
siete escrituras durante la reproducción.

La cola RC se conserva al silenciar y decae hasta el residuo de cuantización.
La fase de salida continúa durante las escrituras. Se detectan los errores
deliberados de plegar estéreo, reiniciar el filtro al escribir y corromper una
unidad Q28 de la traza. Pasa también la regresión original con sus negativos.

![Error y descarga durante mute](CMS-Ruido-Voces-y-Mute.png)

## Error y normalización

La peor estimación RMS del error en los bins examinados entre 20 Hz y 18 kHz
es **{worst:.2f} dB**, respecto a la ganancia continua por 1 V equivalente
de recorrido de un chip completo. La comparación sigue cada cambio público
de las fuentes mediante la misma red continua ideal. No es una medición de
una tarjeta física, un SNR, dBFS ni un suelo de ruido CMS.

Se usa una escala de ensayo común: cada chip a su máximo público equivale a
−1 V y el par puede sumar −2 V. No es la calibración real de los SAA1099.
Difiere de la normalización de una voz activa empleada en la prueba anterior.
La ventana Hann y las longitudes finitas limitan la resolución: las etapas
de ruido tienen espaciado de aproximadamente 97–194 Hz. **No se afirma una cota
continua hasta 20 Hz ni de todo el espectro.** No se resta la media antes de
Hann; la estimación incluye fuga espectral de continua y transitorios.
La evidencia conserva resolución,
RMS de señal/error y máximos temporales por etapa y canal.

## Recursos y siguiente paso

Como el RTL no cambia, siguen vigentes las síntesis de la rama estéreo aislada:
**925–940 ALM y 6 DSP en Cyclone V**, o **2.831–2.866 LE y 16 multiplicadores
de 9 bits en Cyclone IV**, sin RAM. Falta fitting y cierre de temporización;
el total de una tarjeta integrada debe medirse por separado.

El siguiente trabajo local es la temporización OPL2 y su alineación con CMS/DSP,
antes de comprobar la cadena completa de mezcla, mute, volumen y exportación.
La fidelidad del generador de ruido a silicio, las envolventes de arranque y
la calibración física siguen abiertas. Esta batería comprueba cómo procesa
la rama las señales del núcleo fijado; no convierte ese núcleo en un oráculo
de hardware.

Detalles y reproducción: docs/cms-complex.md. Evidencia y hashes:
docs/cms-complex-validation.json y cms-complex-evidence/. No se integra una
máquina ni se publica firmware ni se programa una placa. El paquete excluye
referencias, firmware, herramientas y bitstreams; mantiene las licencias
de cada fuente.
'''.replace(f'{total:,}',f'{total:,}'.replace(',','.')).replace(f'{fast_total:,}',f'{fast_total:,}'.replace(',','.')).replace(f'{writes:,}',f'{writes:,}'.replace(',','.')),encoding='utf-8')
    result.update(total_outputs=total,total_fast_windows=fast_total,total_register_writes=writes,worst_stage_band_error_db=worst,
        evidence_hashes=files,hdl_regression=hdl,previous_sources_unchanged=True,reference_intact=True,
        reused_area=original['area'],area_validation_sha256=sha(ROOT/'docs/cms-prefilter-validation.json'),
        documentation_sha256=sha(ROOT/'docs/cms-complex.md'),packager_sha256=sha(Path(__file__)),plot_sha256=sha(image))
    (ROOT/'docs/cms-complex-validation.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    paths=[ROOT/n for n in ('README.md','LICENSE','.gitignore')]
    for directory in ('rtl','tests','tools','synth','docs','LICENSES','config'):
        paths.extend(p for p in (ROOT/directory).rglob('*') if p.is_file() and '__pycache__' not in p.parts)
    archive=ROOT/'outputs/snark-barker-fpga-cms-ruido.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for path in sorted(paths):
            require(path.suffix.lower() not in ('.hex','.bin','.mem','.exe','.wav','.voc','.s16','.sof','.rbf','.uc','.zip','.pdf'),'excluded '+str(path));z.write(path,path.relative_to(ROOT).as_posix())
        for path in (report,image):z.write(path,path.name)
    with zipfile.ZipFile(archive) as z:require(z.testzip() is None and not any(n.startswith(('reference/','work/','build/')) for n in z.namelist()),'archive integrity and exclusions')
    (ROOT/'outputs/SHA256SUMS-cms-ruido.txt').write_text(''.join(f'{sha(p)}  {p.name}\n' for p in (archive,report,image)),encoding='utf-8')
    print('PASS CMS complex package: four matrices, ten stages, exact states, controls, prior area identities and exclusions')
    print(total,'output samples;',fast_total,'fast windows;',archive.stat().st_size,'archive bytes')
if __name__=='__main__':main()
