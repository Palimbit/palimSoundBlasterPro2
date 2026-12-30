#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Deliver the rejected ordering, its reproducible evidence and project status."""
import json,math,os,shutil,sys,zipfile
from pathlib import Path
from qualify_card import ROOT,sha,require
from cms_alias_model import responses,tone_hz,crosscheck
from mixer_model import transfer

def read(p):return json.loads(p.read_text(encoding='utf-8'))
def check(d):
    for n,h in d.get('source_hashes',d.get('sources',{})).items():require(sha(ROOT/n)==h,'source '+n)

def plot(result,path):
    os.environ['MPLCONFIGDIR']=str(ROOT/'work/cms-alias-matplotlib');sys.path.insert(0,str(ROOT/'work/plot-deps'))
    import numpy as np
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,ax=plt.subplots(figsize=(10,6),layout='constrained');dc=abs(transfer(0)[2]);reference=[];predicted=[]
    for rate,h in ((192000,25),(384000,53)):
        continuous,digital,aperture=responses(np.array([h*tone_hz(7,255)]),rate);factor=2/(np.pi*h)/dc
        reference.append(20*math.log10(factor*abs(continuous[0])));predicted.append(20*math.log10(factor*abs(digital[0]*aperture[0])))
    x=np.arange(2);ax.bar(x-.16,predicted,width=.28,color='#c46b48',label='Promedio → mezcla: cálculo')
    ax.bar(x+.16,reference,width=.28,color='#398f80',label='Red continua antes del muestreo: cálculo')
    positive=[r for r in result['runs'] if r['result']=='pass']
    for clock,color,marker,offset in ((50000000,'#142739','o',-.04),(28125000,'#365bb5','x',.04)):
        values=[next(r['analysis']['spectrum']['measured_candidate_db'] for r in positive if r['clock_hz']==clock and r['rate']==rate) for rate in (192000,384000)]
        ax.scatter(x-.16+offset,values,color=color,marker=marker,s=65,zorder=3,label=f'CMS + RTL, {clock/1e6:g} MHz')
    for i,v in enumerate(reference):ax.text(i+.16,v-2,f'{v:.2f}',ha='center',va='top',fontsize=10)
    ax.axhline(-80,ls='--',color='#6e4669',label='Criterio provisional de línea: −80 dB')
    ax.set(ylim=(-120,-50),xticks=x,xticklabels=['192 kHz internos\nh25: 174,78 → 17,22 kHz','384 kHz internos\nh53: 370,54 → 13,46 kHz'],
        ylabel='Amplitud de la línea plegada (dB respecto a la escala de prueba)',title='El orden de filtrado cambia el alias\nUna voz CMS, octava 7 y registro 255')
    ax.grid(axis='y',alpha=.2);ax.legend(loc='upper right',fontsize=9)
    fig.supxlabel('Normalización: una unidad de recorrido de entrada × |ganancia continua de la red|.\nPrueba aislada y modelo ideal; no dBFS PCM ni medida de una tarjeta.',fontsize=9)
    fig.savefig(path,dpi=150);plt.close(fig)

def main():
    folder=ROOT/'build/cms-alias-qualified';result=read(folder/'result.json');check(result)
    require(result['result']=='pass' and result['source_hashes']==read(folder/'inputs.json')['source_hashes'],'identified pre-run inputs')
    require(not result['proposed_average_then_mixer_accepted'] and not result['rtl_changed'] and not result['board_test'],'experiment rejects candidate; no RTL or board change')
    positives=[r for r in result['runs'] if r['result']=='pass'];negatives=[r for r in result['runs'] if r['result']=='rejected']
    require(len(positives)==4 and {(r['clock_hz'],r['rate']) for r in positives}=={(c,r) for c in (50000000,28125000) for r in (192000,384000)},'native matrix')
    require({r['name'] for r in negatives}=={'negative-bypass','negative-cms-clock'},'native controls')
    require({r['name'] for r in result['numerical_controls']}=={'negative-hz-radians','negative-continuous-as-discrete'} and all(r['result']=='rejected' for r in result['numerical_controls']),'independent-model controls')
    check_again=crosscheck();require(max(check_again.values())<1e-12,'current independent crosscheck')
    require(sha(folder/'spectral-sweep.csv')==result['spectral_sweep_sha256'],'finite sweep identity')
    evidence=ROOT/'docs/cms-alias-evidence';evidence.mkdir(exist_ok=True);files={}
    def collect(source,name):
        require(name not in files,'unique evidence');shutil.copy2(source,evidence/name);files[name]=sha(evidence/name)
    for run in result['runs']:
        path=folder/run['name']
        for name,digest in run['artifact_hashes'].items():
            require(sha(path/name)==digest,'native artifacts '+run['name']+'/'+name);collect(path/name,run['name']+'-'+name)
        if run['result']=='pass':
            analysis=run['analysis'];spectrum=analysis['spectrum']
            require(analysis['windows']==16384 and analysis['exact_aperture_match'] and analysis['exact_mixer_match'],'exact arithmetic of both existing blocks')
            require(abs(spectrum['prediction_difference_db'])<.1 and spectrum['measured_candidate_db']> -80,'measured counterexample')
        else:
            log=(path/('analysis.log' if (path/'analysis.log').exists() else 'simulation.log')).read_text();require(run['assertion'] in log,'specific native rejection')
    for name in ('result.json','inputs.json','spectral-sweep.csv'):collect(folder/name,name)
    hdl_folder=ROOT/'build/hdl-cms-alias';hdl=read(hdl_folder/'result.json');check(hdl)
    require(hdl['result']=='pass' and len(hdl['tests'])==6 and sum(t['result']=='rejected' for t in hdl['tests'])==2,'fresh original regression')
    for test in hdl['tests']:collect(hdl_folder/test['name']/'simulation.log','hdl-'+test['name']+'.log')
    collect(hdl_folder/'result.json','hdl.json')
    for name in ('audio-aperture-validation.json','audio-decimator-validation.json','audio-normalize-validation.json','mixer-equiv-validation.json','dac-volume-validation.json','dac-switched-validation.json','opl-validation.json','cms-validation.json','card-validation.json'):
        previous=read(ROOT/'docs'/name);check(previous)
        for item in previous.get('area',{}).values():
            if 'manifest' in item:check(item['manifest'])
    inventory=read(ROOT/'docs/reference-inventory.json')
    require(len(inventory['files'])==53,'reference inventory count')
    for item in inventory['files']:require(sha(ROOT/'reference/snark-barker'/item['path'])==item['sha256'],'original reference intact')
    total=sum(r['analysis']['windows'] for r in positives);require(total==65536,'complete native sample count')
    image=ROOT/'outputs/CMS-Alias-Orden-Filtrado.png';plot(result,image)
    report=ROOT/'outputs/Estado-y-Siguiente-Paso.md'
    report.write_text('''# Qué queda y qué hemos aclarado

20 de octubre de 2026. El trabajo inmediato sigue en la conversión de las
fuentes a la cadena de audio. Esta vez se ha comprobado el CMS sin modificar
junto con el promedio y el mezclador existentes, en una simulación aislada.

**El promedio delante de la red de mezcla no basta para el criterio de
fidelidad de esta prueba.** Con una voz CMS válida (octava 7, registro 255),
aparecen líneas de alias de unos −63,4 dB a 17,22 kHz con 192 kHz internos,
y −75,7 dB a 13,46 kHz con 384 kHz. El criterio provisional elegido es −80 dB
por línea; no es una especificación de Creative ni una medida de audibilidad.

Las cifras usan una escala normalizada de prueba, no dBFS ni voltios calibrados
de una tarjeta. El nivel activo de una sola voz se representa como −1 V
equivalente únicamente para comparar los caminos.

![Orden de filtrado y alias](CMS-Alias-Orden-Filtrado.png)

Pasan **65.536 ventanas**, cuatro combinaciones de reloj y tasa, con igualdad
exacta del promedio frente a la integración de eventos y del mezclador frente
a su referencia entera. Las amplitudes de alias medidas coinciden con la
predicción espectral a menos de 0,1 dB. Se detectan dos fallos deliberados en
el experimento y dos en los cálculos independientes. Pasa también la regresión
original con sus negativos. Que el experimento pase **confirma el contraejemplo**;
no aprueba esa composición como conversor de alta fidelidad.

Un barrido de las combinaciones de tono del núcleo y armónicos impares hasta
4095 confirma el problema. La red analógica continua aplicada antes de muestrear
atenúa mucho más esas líneas, pero sigue siendo una referencia ideal: no hay
todavía una implementación FPGA de esa alternativa ni garantía para ruido,
varios canales simultáneos o todos los transitorios.

## Lo que queda, en orden

1. **Conversión nativa correcta:** tratar las transiciones CMS y su filtrado
   antes de reducir tasa, completar OPL2 y alinear ambas fuentes con el DAC DSP.
2. **Cadena de audio completa:** unir y verificar mezcla, mute, volumen,
   acoplamiento, decimación y PCM, con unidades y reset comunes. Sus bloques
   ya existen y están probados por separado.
3. **Calibración y contraste:** niveles relativos/absolutos OPL2/CMS, recorrido
   del volumen, respuesta con carga y transitorios frente a referencias físicas.
4. **Cobertura restante de tarjeta:** entrada ADC variable y límites de captura,
   más modos MIDI, gameport RC/redisparo, arranque CMS y contraste físico de
   muestras/tiempos DSP/ADPCM. ADC, MIDI y gameport ya tienen implementación y
   pruebas parciales; no están pendientes desde cero.
5. **Fase posterior de máquina/placa:** CPU–8237–PIC, menú visible de firmware,
   drivers DOS de extremo a extremo, backend, fitting y tiempos. El selector
   por reset en frío ya existe; aún no hay menú OSD conectado. Esta integración
   y la programación de placa quedan fuera de la etapa actual.

Ya funcionan en simulación el bus/IRQ/DMA, ambos caminos DSP, la selección de
perfiles, OPL2 y dos CMS. No hace falta reproducir por separado la alimentación,
conectores ni entrega física de potencia dentro de MiSTer u otra FPGA cuando
el destino usa salida digital. Sí deben conservarse conducta y respuesta sonora
según la política acordada.

Estado técnico consolidado: docs/project-status.md. Experimento y ecuaciones:
docs/cms-alias.md. Trazas y hashes: docs/cms-alias-validation.json y
cms-alias-evidence/. No cambia el RTL: se conservan sus síntesis anteriores,
sin atribuir área a esta composición de prueba. Referencias y firmware siguen
intactos; no hay fitting, bitstream, publicación ni prueba de placa.
''',encoding='utf-8')
    result.update(total_native_windows=total,evidence_hashes=files,hdl_regression=hdl,previous_sources_unchanged=True,
        original_reference_intact=True,packager_sha256=sha(Path(__file__)),documentation_sha256=sha(ROOT/'docs/cms-alias.md'),
        status_document_sha256=sha(ROOT/'docs/project-status.md'),plot_sha256=sha(image))
    (ROOT/'docs/cms-alias-validation.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    paths=[ROOT/n for n in ('README.md','LICENSE','.gitignore')]
    for directory in ('rtl','tests','tools','synth','docs','LICENSES','config'):
        paths.extend(p for p in (ROOT/directory).rglob('*') if p.is_file() and '__pycache__' not in p.parts)
    archive=ROOT/'outputs/snark-barker-fpga-cms-alias.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for path in sorted(paths):
            require(path.suffix.lower() not in ('.hex','.bin','.mem','.exe','.wav','.voc','.s16','.sof','.rbf','.uc','.zip','.pdf'),'excluded '+str(path));z.write(path,path.relative_to(ROOT).as_posix())
        for path in (report,image):z.write(path,path.name)
    with zipfile.ZipFile(archive) as z:require(z.testzip() is None and not any(n.startswith(('reference/','work/','build/')) for n in z.namelist()),'archive integrity and exclusions')
    (ROOT/'outputs/SHA256SUMS-cms-alias.txt').write_text(''.join(f'{sha(p)}  {p.name}\n' for p in (archive,report,image)),encoding='utf-8')
    print('PASS CMS alias evidence: counterexample confirmed; arithmetic, controls, original regression and source identities verified')
    print(total,'native windows;',archive.stat().st_size,'archive bytes')
if __name__=='__main__':main()
