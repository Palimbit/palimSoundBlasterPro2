#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Package real-firmware local DAC event tests, never firmware or references."""
import bisect,json,os,re,shutil,sys,zipfile
from pathlib import Path
from qualify_card import ROOT,sha,require
from package_opl_alignment import read,check
from opl_context import inspect_context
from qualify_audio_aperture import rows

def mute_ramp(path,clock):
    events=rows(path/'events.csv');markers=rows(path/'markers.csv');start=markers[3]['cycle'];stop=markers[4]['cycle']
    starts=[e['cycle'] for e in events];initial=events[bisect.bisect_right(starts,start)-1]
    changes=[dict(cycle=start,code=initial['code'],mute=initial['mute'])]
    for e in events:
        if start<=e['cycle']<stop and (e['code'],e['mute'])!=(changes[-1]['code'],changes[-1]['mute']):changes.append(e)
    require([e['code'] for e in changes if not e['mute']]==list(range(74,0,-1)) and changes[-1]['mute']==1 and changes[-1]['code']==1,'native D3 ramp before clamp')
    codes=[e for e in changes if not e['mute']];periods=[b['cycle']-a['cycle'] for a,b in zip(codes[1:],codes[2:])]
    return dict(initial_code=74,last_unmuted_code=1,strictly_decreasing_by_one=True,clamp_after_ramp=True,
        interior_step_cycles=[min(periods),max(periods)],interior_step_microseconds=[min(periods)/clock*1e6,max(periods)/clock*1e6],
        scope='observed local JT8051 firmware execution, not physical hardware measurement')

def plot(path):
    os.environ['MPLCONFIGDIR']=str(ROOT/'work/native-dsp-audio-matplotlib');sys.path.insert(0,str(ROOT/'work/plot-deps'))
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    folder=ROOT/'build/native-dsp-final/creative-50000000-384000';clock=50000000;rate=384000
    events=rows(folder/'events.csv');markers=rows(folder/'markers.csv');dsp=rows(folder/'dsp.csv');sums=rows(folder/'sum.csv')
    mute=next(e['cycle']-1 for e in events if e['cycle']>=markers[3]['cycle'] and e['mute'])
    fig,(tail,warm)=plt.subplots(2,1,figsize=(12,8),layout='constrained')
    end=lambda tag:((tag+1)*clock+rate-1)//rate
    window=[d for d in dsp if mute-clock//10000<=end(d['tag'])<=mute+clock//5000]
    t=[(end(d['tag'])-mute)/clock*1e6 for d in window]
    tail.plot(t,[d['value']/(1<<28) for d in window],color='#288c7d',lw=2,label='Contribución DSP filtrada y mezclada')
    starts=[e['cycle']-1 for e in events];level=[events[bisect.bisect_right(starts,end(d['tag']))-1]['mute'] for d in window]
    control=tail.twinx();control.step(t,level,where='post',ls='--',color='#8875a0',label='P2.0 → clamp ideal');control.set(ylim=(-.1,1.1),yticks=[0,1],ylabel='Mute ideal')
    tail.axvline(0,ls=':',color='gray');tail.set(xlabel='Tiempo desde el cambio observado de mute (µs)',ylabel='Voltios equivalentes',title='El mute conserva los estados y deja descargar la rama DSP')
    tail.grid(alpha=.2);tail.legend(loc='upper left',fontsize=9);control.legend(loc='lower right',fontsize=9)
    reset=markers[6]['cycle'];window=[s for s in sums if reset-clock//10000<=end(s['tag'])<=reset+clock//2500]
    t=[(end(s['tag'])-reset)/clock*1e6 for s in window]
    for key,label,color in (('left','Suma izquierda','#3b78a2'),('right','Suma derecha','#cf8560')):
        warm.plot(t,[s[key]/(1<<28) for s in window],label=label,color=color,lw=1)
    warm.axvline(0,ls=':',color='gray',label='Inicio de secuencia de reset DSP')
    warm.set(xlabel='Tiempo desde la orden de reset DSP (µs)',ylabel='Voltios equivalentes de ensayo',title='OPL y CMS continúan; la época y los índices de audio no se reinician')
    warm.grid(alpha=.2);warm.legend(loc='lower right',fontsize=9)
    fig.suptitle('DSP con Creative 2.02 en JT8051 · suma con OPL2 y dos CMS',fontsize=16)
    fig.supxlabel('Modelo ideal: sin dinámica R27/C52/transistor ni calibración física OPL/CMS.\nVolumen común, acoplamiento, FIR y PCM aún fuera de esta composición.',fontsize=10)
    fig.savefig(path,dpi=150);plt.close(fig)

def main():
    folder=ROOT/'build/native-dsp-final';result=read(folder/'result.json');check(result);pre=read(folder/'inputs.json')
    require(result['result']=='pass' and result['source_hashes']==pre['source_hashes'],'pre-compilation native identities')
    require(not any(result[k] for k in ('integrated_in_card','board_test','fitter_run','output_chain_complete','firmware_distributed')),'isolated native scope')
    _,external=inspect_context();require(external==result['external_context'],'external OPL identity')
    for name,digest in result['jt8051']['sources'].items():require(sha(ROOT/'reference/jtcores'/name)==digest,'unchanged JT source')
    for name,digest in result['jt8051']['generated'].items():require(sha(ROOT/'build/mcu-deps'/name)==digest,'unchanged JT generated source')
    require(result['firmware_hashes']==pre['firmware_hashes'] and result['firmware_hashes']==dict(creative=sha(ROOT/'work/firmware-compare/sbv202.hex'),anchor=sha(ROOT/'reference/snark-barker/firmware/sb.hex')),'unchanged identified private ROMs')
    positive=[r for r in result['runs'] if r['result']=='pass'];negative=[r for r in result['runs'] if r['result']=='rejected']
    require(len(positive)==8 and {(r['profile'],r['clock_hz'],r['rate']) for r in positive}=={(p,c,r) for p in ('creative','anchor') for c in (50000000,28125000) for r in (192000,384000)},'eight native configurations')
    require({r['name'] for r in negative}=={'creative-negative-tag','creative-negative-ignore-mute','creative-negative-ignore-event'},'three native controls')
    evidence=ROOT/'docs/native-dsp-audio-evidence';evidence.mkdir(exist_ok=True);files={}
    def collect(source,name):
        require(name not in files,'unique evidence');shutil.copy2(source,evidence/name);files[name]=sha(evidence/name)
    ramps={}
    for run in result['runs']:
        path=folder/run['name']
        for name,digest in run['artifact_hashes'].items():
            require(sha(path/name)==digest,'native artifact identity');collect(path/name,run['name']+'-'+name)
        if run['result']=='pass':
            a=run['analysis'];require(a['frames']==16384 and a['pcm_dma_bytes']==128 and all(a[k] for k in ('exact_event_intervals','exact_three_states','exact_sum','warm_dsp_reset_in_epoch')),'native coverage')
            require(a['continuous_state_max_error_volts']<5e-6 and a['collector_latency_cycles']==[27,27],'native numerical and timing limits')
            ramps[run['name']]=mute_ramp(path,run['clock_hz'])
        else:
            log=path/('analysis.log' if (path/'analysis.log').exists() else 'simulation.log');require(run['assertion'] in log.read_text(),'specific native rejection')
            if run['mutant_sha256']:
                mutant=folder/run['compile_name']/'sb_dsp_event_filter.sv';require(sha(mutant)==run['mutant_sha256'],'native mutant identity');collect(mutant,run['name']+'-mutant.sv')
    for name in sorted({r['compile_name'] for r in result['runs']}):
        for log in ('compile.log','build.log'):collect(folder/name/log,name+'-'+log)
    for name in ('inputs.json','result.json'):collect(folder/name,'native-'+name)
    stress_folder=ROOT/'build/dsp-event-stress';stress=read(stress_folder/'result.json');check(stress)
    require(stress['result']=='pass' and stress['source_hashes']==read(stress_folder/'inputs.json')['source_hashes'] and len(stress['runs'])==4,'identified four-state stress')
    for run in stress['runs']:
        a=run['analysis'];require(all(a[k] for k in ('all_durations_both_modes','exact_intervals','exact_three_states','overflow_halts','reset_and_pending_disable')),'stress coverage')
        for name,digest in run['artifact_hashes'].items():
            source=stress_folder/run['name']/name;require(sha(source)==digest,'stress artifact identity');collect(source,'stress-'+run['name']+'-'+name)
    for name in ('inputs.json','result.json'):collect(stress_folder/name,'stress-'+name)
    area_folder=ROOT/'build/dsp-event-area';area_pre=read(area_folder/'inputs.json');check(area_pre);area={}
    number=lambda pattern,text:int(re.search(pattern,text).group(1).replace(',',''))
    for target in ('cv','civ'):
        for clock in (50000000,28125000):
            for rate in (192000,384000):
                key=f'{target}-{clock}-{rate}';path=area_folder/key;manifest=read(path/'sources.json');check(manifest)
                require(manifest['sources']==area_pre['source_hashes'] and manifest['clock_hz']==clock and manifest['output_hz']==rate and manifest['top']=='sb_dsp_event_filter','area identities and parameters')
                require(not any(manifest[k] for k in ('fitter_run','timing_closed','board_test')),'synthesis only')
                summary=path/'reports/sb_dsp_event_area.map.summary';report=path/'reports/sb_dsp_event_area.map.rpt';small=summary.read_text();text=report.read_text()
                require('Successful' in small and '276027' not in text,'successful unambiguous map')
                logic=number(r'Estimate of Logic utilization \(ALMs needed\)\s*;\s*([\d,]+)',text) if target=='cv' else number(r'Total logic elements\s*:\s*([\d,]+)',small)
                mult=number(r'Total DSP Blocks\s*:\s*([\d,]+)',small) if target=='cv' else number(r'Embedded Multiplier 9-bit elements\s*:\s*([\d,]+)',small)
                memory=number(r'Total (?:block )?memory bits\s*:\s*([\d,]+)',small);require(memory==0 and mult==(4 if target=='cv' else 8),'registered queue and shared MAC resources')
                area[key]=dict(logic=logic,logic_unit='estimated ALM' if target=='cv' else 'LE',registers=number(r'Total registers\s*:\s*([\d,]+)',small),multipliers=mult,multiplier_unit='DSP block' if target=='cv' else '9-bit element',memory_bits=memory,manifest=manifest)
                for source in (path/'sources.json',path/'quartus.log',summary,report):collect(source,key+'-'+source.name)
    collect(area_folder/'inputs.json','area-inputs.json')
    hdl_folder=ROOT/'build/hdl-native-dsp';hdl=read(hdl_folder/'result.json');check(hdl)
    require(hdl['result']=='pass' and len(hdl['tests'])==6 and sum(t['result']=='rejected' for t in hdl['tests'])==2,'original regression')
    for test in hdl['tests']:collect(hdl_folder/test['name']/'simulation.log','hdl-'+test['name']+'.log')
    collect(hdl_folder/'result.json','hdl.json')
    for name in ('opl-alignment-validation.json','cms-complex-validation.json','cms-prefilter-validation.json','cms-alias-validation.json','audio-aperture-validation.json','audio-decimator-validation.json','audio-normalize-validation.json','mixer-equiv-validation.json','dac-volume-validation.json','dac-switched-validation.json','opl-validation.json','cms-validation.json','card-validation.json'):
        old=read(ROOT/'docs'/name);check(old)
        for item in old.get('area',{}).values():
            if 'manifest' in item:check(item['manifest'])
    inventory=read(ROOT/'docs/reference-inventory.json');require(len(inventory['files'])==53,'reference count')
    for item in inventory['files']:require(sha(ROOT/'reference/snark-barker'/item['path'])==item['sha256'],'reference byte identity')
    total=sum(r['analysis']['frames'] for r in positive);jobs=sum(r['analysis']['event_jobs'] for r in positive);dma=sum(r['analysis']['pcm_dma_bytes'] for r in positive)
    require(total==131072 and dma==1024,'complete native totals')
    state_error=max(r['analysis']['continuous_state_max_error_volts'] for r in positive);output_error=max(r['analysis']['continuous_output_max_error_volts'] for r in positive)
    image=ROOT/'outputs/DSP-Nativo-Mute-y-Mezcla.png';plot(image);report=ROOT/'outputs/DSP-Nativo-y-Mezcla-de-Audio.md'
    report.write_text(f'''# El DAC del MCU ya participa en la suma de audio

20 de octubre de 2026. La nueva composición local sustituye el término DSP
sintético por **P1 y P2.0 de JT8051 ejecutando Creative 2.02 o Anchor 2.01**.
El byte DAC y cada cambio de mute conservan su instante a resolución del reloj.
Se ejecuta un modelo ideal de DAC/filtro/mute y de su contribución a la mezcla,
una sola vez. Después se suma con OPL2 y dos CMS por índice de muestra.

Pasan **131.072 muestras sumadas**, **{jobs:,} tramos de evento** y
**1.024 bytes DMA comprobados contra P1**, en ocho combinaciones de firmware,
reloj y tasa. Se comparan exactamente cada intervalo, los tres estados DSP y
la suma. El reset de puerto DSP conserva la época de audio mientras OPL/CMS
continúan. En estos recorridos la suma sale a cierre +27 ciclos.

Las trazas también comprueban la rampa de mute del firmware: ambos bajan el
DAC de 74 a 1 antes de activar P2.0. Los pasos interiores observados duran
aproximadamente 101 µs en Creative y 103 µs en Anchor, según esta ejecución
JT8051. La rama conserva tanto esa rampa como la descarga RC posterior;
no es una medición de los tiempos de una tarjeta física.

![Mute y reset DSP sin reiniciar OPL/CMS](DSP-Nativo-Mute-y-Mezcla.png)

El máximo error de cualquier estado frente a la solución continua ideal es
{state_error*1e6:.4f} µV; en la contribución DSP publicada, {output_error*1e6:.4f} µV.
Son errores numéricos bajo tensiones nominales, no mediciones de una tarjeta.
Las escalas OPL/CMS siguen sin calibración física. El clamp de mute es ideal:
la red de base y la dinámica del transistor aún no están representadas.

El estrés de cuatro estados añade **8.192 salidas**, todas las duraciones de
evento en ambos modos, colisiones, cancelación y reset. Si el flujo excede la
capacidad de la cola de ocho trabajos, el bloque lo señala y se detiene.
Se rechazan índices erróneos, coeficientes que ignoran el mute y pérdida de
eventos. Pasa también la regresión original con sus dos controles negativos.

La rama DSP aislada ocupa **1.055–1.338 ALM y 4 DSP en Cyclone V**, o
**2.488–3.033 LE y 8 multiplicadores de 9 bits en Cyclone IV E**, sin RAM.
Son ocho estimaciones Analysis & Synthesis, sin fitting ni cierre temporal.
No son el área de la tarjeta o la cadena completa.

**Siguiente paso:** conectar el volumen y acoplamiento común, FIR y conversión
a PCM, y comprobar el caudal y los transitorios del conjunto. La calibración
física, otros casos de periféricos y la integración de máquina siguen pendientes.

Contrato y reproducción: docs/native-dsp-audio.md. Evidencia y hashes:
docs/native-dsp-audio-validation.json y native-dsp-audio-evidence/. El banco
con MCU/OPL/CMS es GPL-3.0-or-later; los bloques nuevos propios son MIT.
El paquete excluye firmware, referencias, herramientas y bitstreams. No se
programa ninguna placa ni se publica o integra una máquina.
'''.replace(f'{jobs:,}',f'{jobs:,}'.replace(',','.')),encoding='utf-8')
    result.update(total_outputs=total,total_event_jobs=jobs,total_dma_bytes=dma,firmware_mute_ramp=ramps,stress_validation=stress,area=area,hdl_regression=hdl,evidence_hashes=files,
        previous_sources_unchanged=True,reference_intact=True,documentation_sha256=sha(ROOT/'docs/native-dsp-audio.md'),packager_sha256=sha(Path(__file__)),
        packaging_helper_sha256=sha(ROOT/'tools/package_opl_alignment.py'),plot_sha256=sha(image))
    (ROOT/'docs/native-dsp-audio-validation.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    paths=[ROOT/n for n in ('README.md','LICENSE','.gitignore')]
    for directory in ('rtl','tests','tools','synth','docs','LICENSES','config'):
        paths.extend(p for p in (ROOT/directory).rglob('*') if p.is_file() and '__pycache__' not in p.parts)
    archive=ROOT/'outputs/snark-barker-fpga-dsp-nativo-audio.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for path in sorted(paths):
            require(path.suffix.lower() not in ('.hex','.bin','.mem','.exe','.wav','.voc','.s16','.sof','.rbf','.uc','.zip','.pdf','.vvp'),'excluded '+str(path));z.write(path,path.relative_to(ROOT).as_posix())
        for path in (report,image):z.write(path,path.name)
    with zipfile.ZipFile(archive) as z:require(z.testzip() is None and not any(n.startswith(('reference/','work/','build/')) for n in z.namelist()),'archive integrity and exclusions')
    (ROOT/'outputs/SHA256SUMS-dsp-nativo-audio.txt').write_text(''.join(f'{sha(p)}  {p.name}\n' for p in (archive,report,image)),encoding='utf-8')
    print('PASS native DSP audio package: eight firmware cases, exact events and sum, stress, controls, eight maps and preserved references')
    print(total,'joined samples;',jobs,'event jobs;',archive.stat().st_size,'archive bytes')
if __name__=='__main__':main()
