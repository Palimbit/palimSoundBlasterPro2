#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Package measured interval-adapter evidence, with explicit alias limits."""
import bisect,json,os,re,shutil,sys,zipfile
from pathlib import Path
from qualify_card import ROOT,sha,require
from qualify_audio_aperture import rows
from opl_context import inspect_context

def read(p):return json.loads(p.read_text(encoding='utf-8'))
def check(d):
    for name,digest in d.get('source_hashes',d.get('sources',{})).items():require(sha(ROOT/name)==digest,'source '+name)

def plot(path):
    os.environ['MPLCONFIGDIR']=str(ROOT/'work/aperture-matplotlib');sys.path.insert(0,str(ROOT/'work/plot-deps'))
    import numpy as np
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,(ax,pulses)=plt.subplots(2,1,figsize=(11,7),layout='constrained')
    freq=np.linspace(0,48000,3000)
    for rate in (192000,384000):ax.plot(freq/1000,20*np.log10(np.sinc(freq/rate)),label=f'{rate//1000} kHz internos')
    ax.axvline(20,ls='--',color='gray',lw=1);ax.set(xlim=(0,48),ylim=(-1,0.02),xlabel='Frecuencia (kHz)',ylabel='Ganancia (dB)',title='Apertura rectangular ideal: cálculo, sin los filtros de la tarjeta')
    ax.legend();ax.grid(alpha=.2)
    folder=ROOT/'build/audio-aperture-qualified/50000000-192000';events=[r for r in rows(folder/'events.csv') if r['epoch']==0]
    starts=[r['cycle'] for r in events];outputs=rows(folder/'outputs.csv');clock=50000000;rate=192000
    first=1400;begin=(first*clock+rate-1)//rate;end=((first+3)*clock+rate-1)//rate
    cycles=np.arange(begin+1,end+1);values=[events[bisect.bisect_right(starts,int(t))-1]['left']/(1<<28) for t in cycles]
    pulses.step((cycles-begin)/clock*1e6,values,where='pre',lw=.9,color='#a5a9af',label='Nivel retenido (estímulo propio a cadencia CMS)')
    for i in range(first,first+3):
        a=(i*clock+rate-1)//rate;b=((i+1)*clock+rate-1)//rate
        value=next(r['left']/(1<<28) for r in outputs if r['epoch']==0 and r['index']==i)
        pulses.hlines(value,(a-begin)/clock*1e6,(b-begin)/clock*1e6,color='#008e75',lw=3,label='Media RTL de cada ventana' if i==first else None)
        point=events[bisect.bisect_right(starts,b)-1]['left']/(1<<28)
        pulses.plot((b-begin)/clock*1e6,point,'x',color='#ce6552',ms=7,label='Instantánea al cierre' if i==first else None)
    pulses.set(xlim=(0,(end-begin)/clock*1e6),ylim=(-.08,1.15),xlabel='Tiempo desde el inicio de la ventana (µs)',ylabel='Nivel en la escala de prueba (V)',title='La media conserva pulsos entre cierres; no garantiza todo el antialias')
    pulses.grid(alpha=.2);pulses.legend(loc='upper center',fontsize=8,ncol=3)
    fig.suptitle('Adaptación temporal · bloque opcional aislado',fontsize=16);fig.savefig(path,dpi=150);plt.close(fig)

def main():
    folder=ROOT/'build/audio-aperture-qualified';result=read(folder/'result.json');check(result)
    require(result['result']=='pass' and result['source_hashes']==read(folder/'inputs.json')['source_hashes'],'pre-compilation identities')
    positive=[r for r in result['runs'] if r['result']=='pass'];negative=[r for r in result['runs'] if r['result']=='rejected']
    require(len(positive)==4 and {(r['clock_hz'],r['output_hz']) for r in positive}=={(c,r) for c in (50000000,28125000) for r in (192000,384000)},'complete parameter matrix')
    require({r['name'] for r in negative}=={'negative-snapshot','negative-truncation','negative-fixed-period'},'negative matrix')
    evidence=ROOT/'docs/audio-aperture-evidence';evidence.mkdir(exist_ok=True);files={}
    def collect(source,name):
        require(name not in files,'unique evidence');shutil.copy2(source,evidence/name);files[name]=sha(evidence/name)
    for run in result['runs']:
        path=folder/run['name']
        for name,digest in run['artifact_hashes'].items():
            require(sha(path/name)==digest,'trace or log identity '+run['name']+'/'+name);collect(path/name,run['name']+'-'+name)
        if run['result']=='pass':require(run['analysis']['exact_integer_match'] and run['analysis']['max_rounding_error_lsb']<=.5,'integer integration')
        else:
            require(sha(path/'sb_audio_aperture.sv')==run['mutant_sha256'],'mutant identity');collect(path/'sb_audio_aperture.sv',run['name']+'-mutant.sv')
            log=(path/('analysis.log' if (path/'analysis.log').exists() else 'simulation.log')).read_text();require(run['assertion'] in log,'specific failure')
    for name in ('inputs.json','result.json'):collect(folder/name,'suite-'+name)
    audit_folder=ROOT/'build/source-timing-audit';audit=read(audit_folder/'result.json');check(audit)
    require(audit['source_hashes']==read(audit_folder/'inputs.json')['source_hashes'] and audit['result']=='pass','audit inputs')
    _,context=inspect_context()
    require(context==audit['opl_context'] and sha(ROOT/'reference/saa1099/saa1099.sv')==audit['cms_sha256'] and not audit['changed_external_sources'],'native sources unchanged')
    inventory=read(ROOT/'docs/reference-inventory.json')
    for item in inventory['files']:require(sha(ROOT/'reference/snark-barker'/item['path'])==item['sha256'],'Snark Barker reference unchanged')
    for name in ('inputs.json','result.json'):collect(audit_folder/name,'timing-'+name)
    area_folder=ROOT/'build/audio-aperture-area';pre=read(area_folder/'inputs.json');check(pre);area={}
    number=lambda pattern,text:int(re.search(pattern,text).group(1).replace(',',''))
    for target in ('cv','civ'):
        for clock in (50000000,28125000):
            for rate in (192000,384000):
                key=f'{target}-{clock}-{rate}';path=area_folder/key;manifest=read(path/'sources.json');check(manifest)
                require(manifest['sources']==pre['source_hashes'] and manifest['clock_hz']==clock and manifest['output_hz']==rate and manifest['top']=='sb_audio_aperture','area parameters')
                require(not any(manifest[k] for k in ('fitter_run','timing_closed','board_test')),'area-only scope')
                summary=path/'reports/sb_audio_aperture_area.map.summary';report=path/'reports/sb_audio_aperture_area.map.rpt';small=summary.read_text();text=report.read_text()
                require('Successful' in small and '276027' not in text,'successful synthesis')
                logic=number(r'Estimate of Logic utilization \(ALMs needed\)\s*;\s*([\d,]+)',text) if target=='cv' else number(r'Total logic elements\s*:\s*([\d,]+)',small)
                dsp=number(r'Total DSP Blocks\s*:\s*([\d,]+)',small) if target=='cv' else number(r'Embedded Multiplier 9-bit elements\s*:\s*([\d,]+)',small)
                memory=number(r'Total (?:block )?memory bits\s*:\s*([\d,]+)',small);require(dsp==0 and memory==0,'no DSP multiplier or RAM')
                area[key]=dict(logic=logic,registers=number(r'Total registers\s*:\s*([\d,]+)',small),multipliers=dsp,memory_bits=memory,manifest=manifest)
                for item in (path/'sources.json',path/'quartus.log',summary,report):collect(item,key+'-'+item.name)
    collect(area_folder/'inputs.json','area-inputs.json')
    hdl_folder=ROOT/'build/hdl-audio-aperture';hdl=read(hdl_folder/'result.json');check(hdl)
    require(hdl['result']=='pass' and len(hdl['tests'])==6 and sum(t['result']=='rejected' for t in hdl['tests'])==2,'original regression')
    for test in hdl['tests']:collect(hdl_folder/test['name']/'simulation.log','hdl-'+test['name']+'.log')
    collect(hdl_folder/'result.json','hdl.json')
    for name in ('audio-decimator-validation.json','audio-normalize-validation.json','mixer-equiv-validation.json','dac-volume-validation.json','dac-switched-validation.json','card-validation.json','cms-validation.json','opl-validation.json'):
        previous=read(ROOT/'docs'/name);check(previous)
        for item in previous.get('area',{}).values():
            if 'manifest' in item:check(item['manifest'])
    total=sum(r['analysis']['outputs'] for r in positive);require(total==15360,'all output windows')
    events=sum(r['analysis']['source_events'] for r in positive);require(events==71762,'all source transitions')
    image=ROOT/'outputs/Audio-Apertura-Respuesta.png';plot(image)
    report=ROOT/'outputs/Audio-Adaptacion-Temporal.md'
    report.write_text('''# Adaptación temporal de OPL2/CMS: avance y límite pendiente

19 de octubre de 2026. Ya existe un adaptador estéreo opcional que promedia
los niveles retenidos durante cada ventana de 192/384 kHz, a resolución del
reloj de sistema. Conserva el área de pulsos que una instantánea podría perder.
Mantiene la escala de entrada: no calibra los voltios de OPL2/CMS.

Pasan **15.360 ventanas**, con **71.762 eventos de nivel** de estímulos propios,
entre 50 y 28,125 MHz y ambas tasas internas. Todas las salidas coinciden con
una integración independiente por duración de eventos. El error de redondeo
no supera 0,5 LSB. Se ejercitan extremos, medio LSB, pulsos rápidos, eventos
irregulares y cancelación por reset/deshabilitación. Los tres fallos deliberados
(instantánea, truncamiento, período fijo) se detectan. Pasa también la regresión
original con sus negativos.

La auditoría de código confirma OPL2 a 3.579.545/72 Hz y CMS con habilitaciones
a 7.159.090 Hz, con sus registros de salida. **No se debe muestrear CMS sólo
con pcm_valid de OPL2.** Se comprueban los hashes de las fuentes fijadas y de
los 53 archivos de la referencia; permanecen intactos. Los estímulos funcionales
imitan esas cadencias, pero aún no son una composición con los núcleos reales.

![Apertura y conservación de pulsos](Audio-Apertura-Respuesta.png)

## Decisión de fidelidad que sigue abierta

El promedio introduce una apertura rectangular. Su atenuación ideal calculada
a 20 kHz es 0,15559 dB con 192 kHz internos, o 0,03879 dB con 384 kHz. Son cifras
de esta operación, no medidas físicas ni una respuesta completa de la tarjeta.
La temporización conserva la tasa media exacta, con fronteras cuantizadas al
reloj y sin interpolación subciclo.

**Este promedio no garantiza por sí solo el antialias de toda la banda CMS.**
Un alias ya plegado a la banda audible tampoco desaparece en el FIR posterior.
Por eso el bloque queda como alternativa comprobada, sin adoptarlo aún como
conversor definitivo. El siguiente paso es cuantificar ese residuo con las
transiciones nativas y la red analógica, y resolverlo antes de cerrar la cadena.

## Área del adaptador aislado

| FPGA | Reloj (MHz) | Rejilla (kHz) | Lógica estimada | Registros | DSP / RAM |
|---|---:|---:|---:|---:|---:|
'''+''.join(f'| {"Cyclone V" if k.startswith("cv-") else "Cyclone IV"} | {v["manifest"]["clock_hz"]/1e6:g} | {v["manifest"]["output_hz"]//1000} | {v["logic"]} {"ALM" if k.startswith("cv-") else "LE"} | {v["registers"]} | 0 / 0 |\n' for k,v in area.items())+'''
Analysis & Synthesis exclusivamente; faltan fitting, cierre de temporización
y prueba de placa. La salida se registra 39–41 ciclos después del cierre de
ventana y conserva su valor entre pulsos. Reset o deshabilitación cancelan
también la división en curso. No se ha modificado el reset del DSP/MCU, el
selector de perfil ni las composiciones anteriores.

Detalles y reproducción: docs/audio-aperture.md. Evidencia y hashes:
docs/audio-aperture-validation.json y audio-aperture-evidence/. El paquete
excluye referencias, firmware, fuentes OPL externas, herramientas y bitstreams.
Sigue pendiente la composición completa, la calibración absoluta y la decisión
final de conversión nativa antes de integrar una máquina o backend.
''',encoding='utf-8')
    result.update(area=area,native_timing_audit=audit,hdl_regression=hdl,total_outputs=total,total_source_events=events,
        evidence_hashes=files,previous_sources_unchanged=True,reference_intact=True,
        documentation_sha256=sha(ROOT/'docs/audio-aperture.md'),packager_sha256=sha(Path(__file__)),response_plot_sha256=sha(image),
        final_high_fidelity_native_converter=False)
    (ROOT/'docs/audio-aperture-validation.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    paths=[ROOT/n for n in ('README.md','LICENSE','.gitignore')]
    for directory in ('rtl','tests','tools','synth','docs','LICENSES','config'):
        paths.extend(p for p in (ROOT/directory).rglob('*') if p.is_file() and '__pycache__' not in p.parts)
    archive=ROOT/'outputs/snark-barker-fpga-adaptacion-temporal.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for path in sorted(paths):
            require(path.suffix.lower() not in ('.hex','.bin','.mem','.exe','.wav','.voc','.s16','.sof','.rbf','.uc','.zip','.pdf'),'excluded '+str(path));z.write(path,path.relative_to(ROOT).as_posix())
        for path in (report,image):z.write(path,path.name)
    with zipfile.ZipFile(archive) as z:require(z.testzip() is None and not any(n.startswith(('reference/','work/','build/')) for n in z.namelist()),'archive integrity and exclusions')
    (ROOT/'outputs/SHA256SUMS-adaptacion-temporal.txt').write_text(''.join(f'{sha(p)}  {p.name}\n' for p in (archive,report,image)),encoding='utf-8')
    print('PASS aperture package: exact event integration, negatives, audit, eight area estimates, prior sources and exclusions')
    print(total,'outputs;',events,'source events;',archive.stat().st_size,'archive bytes')
if __name__=='__main__':main()
