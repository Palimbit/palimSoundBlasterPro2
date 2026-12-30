#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Deliver finite transient and margin evidence; preserve area distinctions."""
import csv,json,os,shutil,sys,zipfile
from pathlib import Path
from qualify_card import ROOT,sha,require
from package_audio_response import identities,read

def plot(path,result):
    os.environ['MPLCONFIGDIR']=str(ROOT/'work/audio-transients-matplotlib');sys.path.insert(0,str(ROOT/'work/plot-deps'))
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    def rows(name):
        with name.open() as f:return list(csv.DictReader(f))
    base=ROOT/'build/audio-transients-final';normal=rows(base/'50000000-384000-48000-0/comparison.csv');stress=rows(base/'50000000-384000-48000-1/comparison.csv')
    fig,axes=plt.subplots(2,2,figsize=(12,8),layout='constrained');steps,overload,tail,refine=axes.flat
    t=[float(r['time_ms']) for r in normal]
    steps.plot(t,[float(r['rtl_left']) for r in normal],label='RTL izquierda',color='#286c95',lw=2)
    steps.plot(t,[float(r['reference_left']) for r in normal],label='Referencia continua + FIR',color='#c37c4a',lw=1,ls='--')
    steps.set(title='Pasos, mute y cambios de volumen',xlabel='Tiempo de extremo FIR (ms)',ylabel='Voltios equivalentes');steps.legend(fontsize=9)
    t=[float(r['time_ms']) for r in stress]
    overload.plot(t,[float(r['rtl_left']) for r in stress],label='Antes de PCM16',color='#286c95',lw=2)
    overload.plot(t,[float(r['narrow_left'])/32768 for r in stress],label='Salida de ensayo ±1 V',color='#be783f',ls='--',lw=1.5)
    overload.set(title='Sobrecarga artificial y vuelta al rango',xlabel='Tiempo de extremo FIR (ms)',ylabel='Voltios equivalentes');overload.legend(fontsize=9)
    fine=rows(base/'50000000-384000-48000-0/fine.csv');selected=[r for r in fine if r['setting']=='0'][::8];start=int(selected[0]['tag'])
    for key,label,color in (('left','Izquierda','#286c95'),('right','Derecha','#68916c')):
        tail.plot([(int(r['tag'])-start)/1536 for r in selected],[int(r[key])*1000/(1<<28) for r in selected],label=label,color=color,lw=2)
    tail.set(title='Volumen cero: C1 conserva su carga',xlabel='Tiempo desde el ajuste cero (ms)',ylabel='Salida común antes del FIR (mV)');tail.legend(fontsize=9)
    for run in result['runs']:
        if run['mode']!=1:continue
        points=run['analysis']['floating_grid_refinement']['points']
        label=f"{run['clock_hz']/1e6:g} MHz · {run['grid_hz']//1000}→{run['pcm_hz']//1000} kHz"
        refine.semilogy([r['fine_hz']/1e6 for r in points],[r['max_error_volts']*1e6 for r in points],marker='o',label=label,lw=1.5)
    refine.set(title='Refinamiento numérico de la sobrecarga',xlabel='Rejilla del modelo flotante (MHz)',ylabel='Máxima diferencia continua (µV)',xticks=[1.536,3.072,6.144]);refine.legend(fontsize=8)
    for ax in axes.flat:ax.grid(alpha=.2)
    fig.suptitle('Transitorios y márgenes de audio',fontsize=16)
    fig.supxlabel('Tensiones de ensayo sin calibración física · mute ideal · misma reducción FIR en candidato y referencia.\n3,072 y 6,144 MHz son experimentos flotantes; no corresponden a una implementación RTL de esas tasas.',fontsize=10)
    fig.savefig(path,dpi=150);plt.close(fig)

def main():
    folder=ROOT/'build/audio-transients-final';result=read(folder/'result.json');identities(result)
    require(result['result']=='pass' and not result['probe'] and not result['rtl_changed'],'final unchanged transient sources')
    require(result['source_hashes']==read(folder/'inputs.json')['source_hashes'],'matching transient input manifest')
    for name,digest in result['tools'].items():require(sha(Path(name))==digest,'transient tool identity')
    from qualify_audio_response import CONFIGS
    require(len(result['runs'])==8 and {(r['clock_hz'],r['grid_hz'],r['pcm_hz'],r['mode']) for r in result['runs']}=={(*c,m) for c in CONFIGS for m in (0,1)},'eight declared transient cases')
    require({r['name'] for r in result['negative_controls']}=={'clear-c1','instant-mute','pcm-scale'} and all(r['result']=='rejected' for r in result['negative_controls']),'three specific analysis negatives')
    evidence=ROOT/'docs/audio-transients-evidence';evidence.mkdir(exist_ok=True);files={}
    def collect(source,name):
        require(name not in files,'unique transient artifact');shutil.copy2(source,evidence/name);files[name]=sha(evidence/name)
    for run in result['runs']:
        a=run['analysis'];require(run['result']=='pass' and all(a[k] for k in ('exact_source_outputs','exact_common_states','exact_fir','exact_pcm')),'complete exact transient stages')
        for name,digest in run['artifact_hashes'].items():
            source=folder/run['name']/name;require(sha(source)==digest,'transient artifact identity');collect(source,run['name']+'-'+name)
    for compiled in sorted(folder.glob('compile-*')):
        for name in ('compile.log','build.log'):collect(compiled/name,compiled.name+'-'+name)
    for name in ('inputs.json','result.json'):collect(folder/name,name)
    # Retain the earlier failed all-case tolerance as diagnostic history only.
    collect(ROOT/'build/audio-transients-probe/inputs.json','diagnostic-first-probe-inputs.json')
    collect(ROOT/'build/audio-transients-probe-run.log','diagnostic-first-probe-failure.log')
    hfolder=ROOT/'build/hdl-audio-transients-qualified';hdl=read(hfolder/'result.json');identities(hdl,'sources')
    require(hdl['result']=='pass' and len(hdl['tests'])==6 and sum(r['result']=='rejected' for r in hdl['tests'])==2,'fresh original regression with RTL negatives')
    for test in hdl['tests']:
        collect(hfolder/test['name']/'simulation.log','hdl-'+test['name']+'.log')
        build_log=hfolder/test['name']/'build.log'
        require(' -x c++-header ' not in build_log.read_text() and '__pch.h.fast.gch' not in build_log.read_text(),'identified regression build without PCH caches')
        collect(build_log,'hdl-'+test['name']+'-build.log')
    collect(ROOT/'tools/low_disk_make.mk','hdl-low-disk-make.mk')
    collect(hfolder/'result.json','hdl.json')
    base_path=ROOT/'docs/audio-chain-validation.json';baseline=read(base_path)
    require(sha(base_path)==read(folder/'inputs.json')['area_validation_sha256'],'pinned existing area validation')
    manifest=read(ROOT/'build/audio-chain-area-final/inputs.json');identities(manifest)
    for key,item in baseline['area'].items():
        require(item['manifest']['sources']==manifest['source_hashes'] and not item['manifest']['fitter_run'] and not item['manifest']['timing_closed'],'unchanged area sources and scope')
        p=ROOT/'build/audio-chain-area-final'/key
        for name,source in (('sources.json',p/'sources.json'),('sb_audio_chain_area.map.summary',p/'reports/sb_audio_chain_area.map.summary'),('sb_audio_chain_area.map.rpt',p/'reports/sb_audio_chain_area.map.rpt')):
            require(sha(source)==baseline['evidence_hashes'][key+'-'+name],'reused map identity')
        collect(p/'reports/sb_audio_chain_area.map.summary',key+'-reused.map.summary')
    collect(base_path,'reused-audio-chain-validation.json');collect(ROOT/'build/audio-chain-area-final/inputs.json','reused-area-inputs.json')
    inventory=read(ROOT/'docs/reference-inventory.json');require(len(inventory['files'])==53,'reference file count')
    for item in inventory['files']:require(sha(ROOT/'reference/snark-barker'/item['path'])==item['sha256'],'reference byte identity')
    normals=[r for r in result['runs'] if r['mode']==0];overloads=[r for r in result['runs'] if r['mode']==1]
    total={k:sum(r['analysis'][k] for r in result['runs']) for k in ('fine_frames','pcm_frames','busy_volume_changes')}
    require(total==dict(fine_frames=327680,pcm_frames=15360,busy_volume_changes=16),'complete transient sample totals')
    normal_error=max(r['analysis']['continuous_max_error_volts'] for r in normals);overload_error=max(r['analysis']['continuous_max_error_volts'] for r in overloads)
    headroom=min(r['analysis']['default_pcm_headroom_db'] for r in result['runs']);mac_margin=min(m['headroom_bits'] for r in result['runs'] for m in r['analysis']['observed_accumulators'].values())
    image=ROOT/'outputs/Transitorios-de-Audio.png';plot(image,result)
    rows='\n'.join(f"| {r['clock_hz']/1e6:g} MHz | {r['grid_hz']//1000}→{r['pcm_hz']//1000} kHz | {r['analysis']['continuous_max_error_volts']*1e6:.2f} µV | {overloads[i]['analysis']['continuous_max_error_volts']*1e6:.2f} µV |" for i,r in enumerate(normals))
    report=ROOT/'outputs/Transitorios-y-Margenes-de-Audio.md'
    report.write_text(f'''# Transitorios y márgenes de audio

Pasan **8 ensayos**, **327.680 extremos finos** y **15.360 muestras PCM**,
incluido el arranque. Cubren ambos relojes, rejillas y salidas, pasos DAC,
mute/desmute, cambios de código durante mute, mezcla estéreo y cuatro ajustes
de volumen. Los **16 cambios de volumen** se realizan durante cálculos activos.
Las contribuciones, estados comunes, FIR y PCM coinciden con el cálculo entero.

![Transitorios y convergencia](Transitorios-de-Audio.png)

La comparación con una red continua de 17 estados y el mismo FIR alcanza
**{normal_error*1e6:.2f} µV** en el escenario de controles y
**{overload_error*1e6:.2f} µV** con la sobrecarga artificial. Son diferencias
numéricas de tensiones de ensayo, anteriores a PCM16.

| Reloj | Rejilla→PCM | Máximo con controles | Máximo con sobrecarga |
|---|---|---|---|
{rows}

El sondeo inicial de 100 µV para ambos escenarios falló con el salto OPL
artificial de +7 a −7 V. Se conserva ese fallo. Los criterios finales son
100 µV para controles y 1 mV para sobrecarga; no son tolerancias físicas.
El refinamiento flotante a 3,072 y 6,144 MHz reduce el error en cada caso,
confirmando el efecto del paso temporal. Esas tasas no están implementadas
en RTL y no tienen estimación de recursos ni temporización.

La salida habitual de ±4 V conserva al menos **{headroom:.2f} dB de margen**
en estos estímulos. Una salida paralela de ensayo de ±1 V satura correctamente
en ambas polaridades y recupera el rango sin reset. No hay clipping intermedio.
Los totales MAC observados conservan al menos **{mac_margin:.2f} bits** de
margen; esto no prueba todas las entradas posibles. Con volumen cero permanece
la cola de C1. El ensayo de 42,667 ms no alcanza su asentamiento completo.

Se rechazan tres referencias erróneas: borrar C1 con volumen cero, borrar
todos los estados DSP al activar mute y confundir las escalas PCM.
La regresión original pasa con sus dos mutantes RTL. Se conserva el RTL y
su síntesis: **4.377–4.556 ALM, 35 DSP y 32.768 bits de RAM** para el audio
propio en Cyclone V, sin MCU/ROM, motores OPL/CMS, ISA ni máquina. No hay
fitting, cierre temporal o prueba de placa.

Quedan calibración física, mayor cobertura de fuentes nativas, combinaciones
de peor caso y casos pendientes de periféricos. El mute sigue siendo ideal.
Contrato y reproducción: docs/audio-transients.md. Hashes y evidencia:
audio-transients-validation.json y audio-transients-evidence/. El paquete
contiene fuentes/documentos y las trazas nuevas; no duplica trazas históricas
ni incluye firmware, referencias, herramientas o productos de compilación.
''',encoding='utf-8')
    result.update(totals=total,normal_continuous_max_error_volts=normal_error,overload_continuous_max_error_volts=overload_error,
        minimum_observed_default_pcm_headroom_db=headroom,minimum_observed_mac_headroom_bits=mac_margin,
        area=baseline['area'],reused_area_validation_sha256=sha(base_path),hdl_regression=hdl,
        hdl_build_configuration=dict(makefiles_preload='tools/low_disk_make.mk',sha256=sha(ROOT/'tools/low_disk_make.mk'),precompiled_headers=False,reason='Earlier regression attempts exhausted disk while writing PCH; source and Verilator runtime unchanged.'),reference_intact=True,
        evidence_hashes=files,documentation_sha256=sha(ROOT/'docs/audio-transients.md'),packager_sha256=sha(Path(__file__)),plot_sha256=sha(image))
    validation=ROOT/'docs/audio-transients-validation.json';validation.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    paths=[ROOT/n for n in ('README.md','LICENSE','.gitignore')]
    for directory in ('rtl','tests','tools','synth','LICENSES','config'):paths.extend(p for p in (ROOT/directory).rglob('*') if p.is_file() and '__pycache__' not in p.parts)
    paths.extend(p for p in (ROOT/'docs').iterdir() if p.is_file());paths.extend(p for p in evidence.iterdir() if p.is_file())
    archive=ROOT/'outputs/snark-barker-fpga-transitorios-audio.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('BUNDLE-NOTES.txt','Source/documents snapshot plus audio-transients evidence only. Earlier raw evidence folders remain in earlier packages. Firmware, reference clones, tools, build products and FPGA programming files are excluded. No board test, fitting or publication.\n')
        for p in sorted(paths):
            require(p.suffix.lower() not in ('.hex','.bin','.mem','.exe','.wav','.voc','.s16','.sof','.rbf','.uc','.zip','.pdf','.vvp'),'excluded payload '+str(p));z.write(p,p.relative_to(ROOT).as_posix())
        for p in (report,image):z.write(p,p.name)
    with zipfile.ZipFile(archive) as z:require(z.testzip() is None and not any(n.startswith(('reference/','work/','build/')) for n in z.namelist()),'archive integrity and exclusions')
    (ROOT/'outputs/SHA256SUMS-transitorios-audio.txt').write_text(''.join(f'{sha(p)}  {p.name}\n' for p in (archive,report,image,validation)),encoding='utf-8')
    print('PASS transient package',total,archive.stat().st_size,'bytes')
if __name__=='__main__':main()
