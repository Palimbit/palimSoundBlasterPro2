#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Package the isolated fast CMS alternative, retaining its fidelity limits."""
import json,os,re,shutil,sys,zipfile
from pathlib import Path
from qualify_card import ROOT,sha,require
from cms_prefilter_model import emit

def read(p):return json.loads(p.read_text(encoding='utf-8'))
def check(d):
    for n,h in d.get('source_hashes',d.get('sources',{})).items():require(sha(ROOT/n)==h,'source '+n)

def plot(result,path):
    os.environ['MPLCONFIGDIR']=str(ROOT/'work/cms-prefilter-matplotlib');sys.path.insert(0,str(ROOT/'work/plot-deps'))
    import numpy as np
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    old=read(ROOT/'docs/cms-alias-validation.json');old_runs=[r for r in old['runs'] if r['result']=='pass' and r['clock_hz']==50000000]
    native=[r for r in result['runs'] if r['result']=='pass' and not r['synthetic'] and r['clock_hz']==50000000]
    previous=[next(r['analysis']['spectrum']['measured_candidate_db'] for r in old_runs if r['rate']==rate) for rate in (192000,384000)]
    current=[next(r['analysis']['spectrum']['line_db'] for r in native if r['rate']==rate) for rate in (192000,384000)]
    fig,ax=plt.subplots(figsize=(10,6),layout='constrained');x=np.arange(2)
    ax.bar(x-.16,previous,.28,color='#bb6b50',label='Promedio a tasa de salida → mezcla')
    ax.bar(x+.16,current,.28,color='#228e80',label='Rama filtrada a 1,536 MHz → reducción')
    for values,offset in ((previous,-.16),(current,.16)):
        for i,value in enumerate(values):ax.text(i+offset,value-2,f'{value:.2f} dB',ha='center',va='top')
    ax.axhline(-80,ls='--',color='#614c79',label='Criterio provisional de la línea: −80 dB')
    ax.set(ylim=(-120,-50),xticks=x,xticklabels=['192 kHz\nh25 plegado a 17,22 kHz','384 kHz\nh53 plegado a 13,46 kHz'],
        ylabel='Amplitud de alias respecto a la escala de prueba (dB)',title='CMS: filtrar antes de reducir tasa\nRTL, reloj de 50 MHz, una voz en octava 7 / registro 255')
    ax.grid(axis='y',alpha=.2);ax.legend(loc='upper right',fontsize=9)
    fig.supxlabel('Nivel activo normalizado a −1 V equivalente; referencia: recorrido de una unidad × |ganancia DC|.\nNo es dBFS PCM ni una medición de la tarjeta. Otros modos CMS siguen pendientes.',fontsize=9)
    fig.savefig(path,dpi=150);plt.close(fig)

def main():
    folder=ROOT/'build/cms-prefilter-final';result=read(folder/'result.json');check(result)
    require(result['result']=='pass' and result['source_hashes']==read(folder/'inputs.json')['source_hashes'],'pre-compilation identities')
    require((ROOT/'rtl/analog/sb_cms_prefilter_coeffs.svh').read_text(encoding='utf-8')==emit(),'derived coefficients')
    positives=[r for r in result['runs'] if r['result']=='pass'];native=[r for r in positives if not r['synthetic']];stress=[r for r in positives if r['synthetic']]
    require(len(native)==4 and {(r['clock_hz'],r['rate']) for r in native}=={(c,r) for c in (50000000,28125000) for r in (192000,384000)},'native matrix')
    require(len(stress)==2 and {r['clock_hz'] for r in stress}=={50000000,28125000},'synthetic matrix')
    negatives=[r for r in result['runs'] if r['result']=='rejected'];require({r['name'] for r in negatives}=={'negative-snapshot','negative-duration','negative-phase'},'three controls')
    evidence=ROOT/'docs/cms-prefilter-evidence';evidence.mkdir(exist_ok=True);files={}
    def collect(source,name):
        require(name not in files,'unique evidence');shutil.copy2(source,evidence/name);files[name]=sha(evidence/name)
    for run in result['runs']:
        path=folder/run['name']
        for name,digest in run['artifact_hashes'].items():
            require(sha(path/name)==digest,'trace identity '+run['name']+'/'+name);collect(path/name,run['name']+'-'+name)
        if run['result']=='pass':
            require(run['analysis']['exact_fast_mean'] and run['analysis']['exact_six_states'] and run['analysis']['integer_float_state_max_error_volts']<1e-6,'all means and states')
        else:
            mutant=path/('sb_audio_fast_aperture.sv' if run['name']=='negative-snapshot' else 'sb_cms_prefilter.sv')
            require(sha(mutant)==run['mutant_sha256'],'mutant identity');collect(mutant,run['name']+'-mutant.sv')
            log=(path/('analysis.log' if (path/'analysis.log').exists() else 'simulation.log')).read_text();require(run['assertion'] in log,'specific negative')
    for name in ('inputs.json','result.json'):collect(folder/name,'suite-'+name)
    characterization=ROOT/'build/cms-prefilter-characterized';study=read(characterization/'result.json');check(study)
    require(study['result']=='pass' and study['source_hashes']==read(characterization/'inputs.json')['source_hashes'] and study['configurations']==4096,'identified finite sweep')
    require(study['modal_matrix_max_error']<1e-12 and len(study['matrix_controls'])==2 and all(r['result']=='rejected' for r in study['matrix_controls']),'independent transition matrices')
    require(sha(characterization/'sweep.csv')==study['sweep_sha256'],'sweep identity')
    for name in ('inputs.json','result.json','sweep.csv'):collect(characterization/name,'characterization-'+name)
    area_folder=ROOT/'build/cms-prefilter-area';pre=read(area_folder/'inputs.json');check(pre);area={}
    number=lambda pattern,text:int(re.search(pattern,text).group(1).replace(',',''))
    for target in ('cv','civ'):
        for clock in (50000000,28125000):
            for rate in (192000,384000):
                key=f'{target}-{clock}-{rate}';path=area_folder/key;manifest=read(path/'sources.json');check(manifest)
                require(manifest['sources']==pre['source_hashes'] and manifest['top']=='sb_cms_prefilter' and manifest['clock_hz']==clock and manifest['output_hz']==rate and manifest['fast_hz']==1536000,'area parameters')
                require(not any(manifest[k] for k in ('fitter_run','timing_closed','board_test')),'synthesis only')
                summary=path/'reports/sb_cms_prefilter_area.map.summary';report=path/'reports/sb_cms_prefilter_area.map.rpt';small=summary.read_text();text=report.read_text()
                require('Successful' in small and '276027' not in text,'successful inference')
                logic=number(r'Estimate of Logic utilization \(ALMs needed\)\s*;\s*([\d,]+)',text) if target=='cv' else number(r'Total logic elements\s*:\s*([\d,]+)',small)
                multipliers=number(r'Total DSP Blocks\s*:\s*([\d,]+)',small) if target=='cv' else number(r'Embedded Multiplier 9-bit elements\s*:\s*([\d,]+)',small)
                memory=number(r'Total (?:block )?memory bits\s*:\s*([\d,]+)',small);require(memory==0 and multipliers==(6 if target=='cv' else 16),'zero RAM and shared stereo MAC resources')
                area[key]=dict(logic=logic,registers=number(r'Total registers\s*:\s*([\d,]+)',small),multipliers=multipliers,memory_bits=memory,manifest=manifest)
                for item in (path/'sources.json',path/'quartus.log',summary,report):collect(item,key+'-'+item.name)
    collect(area_folder/'inputs.json','area-inputs.json')
    hdl_folder=ROOT/'build/hdl-cms-prefilter';hdl=read(hdl_folder/'result.json');check(hdl)
    require(hdl['result']=='pass' and len(hdl['tests'])==6 and sum(t['result']=='rejected' for t in hdl['tests'])==2,'original regression')
    for test in hdl['tests']:collect(hdl_folder/test['name']/'simulation.log','hdl-'+test['name']+'.log')
    collect(hdl_folder/'result.json','hdl.json')
    for name in ('cms-alias-validation.json','audio-aperture-validation.json','audio-decimator-validation.json','audio-normalize-validation.json','mixer-equiv-validation.json','dac-volume-validation.json','dac-switched-validation.json','opl-validation.json','cms-validation.json','card-validation.json'):
        previous=read(ROOT/'docs'/name);check(previous)
        for item in previous.get('area',{}).values():
            if 'manifest' in item:check(item['manifest'])
    inventory=read(ROOT/'docs/reference-inventory.json')
    for item in inventory['files']:require(sha(ROOT/'reference/snark-barker'/item['path'])==item['sha256'],'original reference intact')
    total=sum(r['analysis']['output_samples'] for r in positives);fast_total=sum(r['analysis']['fast_samples'] for r in positives)
    require(total==70656 and fast_total==413696,'complete totals')
    image=ROOT/'outputs/CMS-Prefiltrado-Alias.png';plot(result,image)
    report=ROOT/'outputs/CMS-Filtrado-Antes-de-Reducir.md'
    native_lines={r['name']:r['analysis']['spectrum']['line_db'] for r in native}
    report.write_text('''# CMS: alternativa que filtra antes de reducir tasa

20 de octubre de 2026. Nueva rama estéreo propia, aislada: mantiene el modelo
RC de CMS a **1,536 MHz** y publica su contribución filtrada a 192/384 kHz.
El núcleo CMS y las composiciones anteriores permanecen intactos.

El caso que fallaba mejora en RTL: la línea alrededor de −63,4 dB con 192 kHz
baja a unos **−84,9 dB**; la de −75,7 dB con 384 kHz baja a aproximadamente
**−110 dB**. Cumple el criterio provisional de −80 dB para esos tonos.
La escala es la del experimento (una voz normalizada a −1 V equivalente),
no dBFS PCM ni una calibración física de la tarjeta.

![Alias medido antes y después](CMS-Prefiltrado-Alias.png)

Pasan **70.656 salidas y 413.696 ventanas rápidas estéreo**: medias y seis
estados comparados exactamente con referencias enteras, ambos relojes,
entradas independientes, extremos, cambios irregulares y cancelación por
reset/deshabilitación. Se detectan los tres fallos deliberados del RTL y dos
de las matrices; pasa también la regresión original con sus negativos.

El barrido numérico finito de tonos da un error máximo de línea de unos
−100,07 dB frente al circuito continuo en la banda examinada. No es una cota
del ruido CMS, del espectro infinito ni de todos los transitorios. El contraste
temporal del tono nativo con una referencia que sigue cada flanco presenta
unos 33 µV de error máximo y 6,6 µV RMS en la escala de prueba. Son magnitudes
distintas: no se afirma error instantáneo inferior a −80 dB.

## Ocupación de la rama estéreo aislada

Incluye promedio rápido, dos divisores y los tres estados RC por canal.
No incluye los sintetizadores ni las demás ramas de audio.

| FPGA | Reloj MHz | Salida kHz | Lógica estimada | Registros | Multiplicadores | RAM |
|---|---:|---:|---:|---:|---:|---:|
'''+''.join(f'| {"Cyclone V" if k.startswith("cv-") else "Cyclone IV"} | {v["manifest"]["clock_hz"]/1e6:g} | {v["manifest"]["output_hz"]//1000} | {v["logic"]} {"ALM" if k.startswith("cv-") else "LE"} | {v["registers"]} | {v["multipliers"]} {"DSP" if k.startswith("cv-") else "elementos de 9 bits"} | 0 |\n' for k,v in area.items())+'''
Son resultados de Analysis & Synthesis; faltan fitting, cierre de temporización
y placa. **No deben sumarse directamente al total anterior de la tarjeta**:
la nueva salida ya contiene la ganancia y el polo CMS de mezcla. La composición
deberá evitar procesarlos dos veces y medir el conjunto.

## Siguiente paso

Ampliar ruido, varias voces/chips y cambios de registro; después alinear CMS
con OPL2/DSP y probar la cadena completa. La alternativa es prometedora y pasa
los casos documentados, pero todavía no acredita fidelidad completa de CMS.
Las amplitudes físicas, el menú de máquina, fitting y pruebas de placa siguen
en sus fases separadas. No se ha integrado ni programado hardware.

Detalles y reproducción: docs/cms-prefilter.md. Evidencia y hashes:
docs/cms-prefilter-validation.json y cms-prefilter-evidence/. Se conserva el
historial del experimento anterior que rechazaba el orden lento. El paquete
excluye referencias, firmware, herramientas y bitstreams; se mantienen MIT
para el RTL propio y GPL para el banco que compone CMS.
''',encoding='utf-8')
    result.update(area=area,characterization=study,hdl_regression=hdl,total_outputs=total,total_fast_windows=fast_total,
        native_alias_lines_db=native_lines,evidence_hashes=files,previous_sources_unchanged=True,original_reference_intact=True,
        documentation_sha256=sha(ROOT/'docs/cms-prefilter.md'),packager_sha256=sha(Path(__file__)),plot_sha256=sha(image))
    (ROOT/'docs/cms-prefilter-validation.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    paths=[ROOT/n for n in ('README.md','LICENSE','.gitignore')]
    for directory in ('rtl','tests','tools','synth','docs','LICENSES','config'):
        paths.extend(p for p in (ROOT/directory).rglob('*') if p.is_file() and '__pycache__' not in p.parts)
    archive=ROOT/'outputs/snark-barker-fpga-cms-prefiltrado.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for path in sorted(paths):
            require(path.suffix.lower() not in ('.hex','.bin','.mem','.exe','.wav','.voc','.s16','.sof','.rbf','.uc','.zip','.pdf'),'excluded '+str(path));z.write(path,path.relative_to(ROOT).as_posix())
        for path in (report,image):z.write(path,path.name)
    with zipfile.ZipFile(archive) as z:require(z.testzip() is None and not any(n.startswith(('reference/','work/','build/')) for n in z.namelist()),'archive integrity and exclusions')
    (ROOT/'outputs/SHA256SUMS-cms-prefiltrado.txt').write_text(''.join(f'{sha(p)}  {p.name}\n' for p in (archive,report,image)),encoding='utf-8')
    print('PASS fast CMS package: exact states, native alias improvement, controls, eight area estimates and identities')
    print(total,'outputs;',fast_total,'fast windows;',archive.stat().st_size,'archive bytes')
if __name__=='__main__':main()
