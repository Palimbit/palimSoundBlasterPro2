#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Package source-identified global response evidence without historical traces."""
import csv,json,os,shutil,sys,zipfile
from pathlib import Path
from qualify_card import ROOT,sha,require

def read(path):return json.loads(path.read_text(encoding='utf-8'))

def identities(record,key='source_hashes'):
    for name,digest in record[key].items():require(sha(ROOT/name)==digest,'unchanged source '+name)

def plot(path,result):
    os.environ['MPLCONFIGDIR']=str(ROOT/'work/audio-response-matplotlib');sys.path.insert(0,str(ROOT/'work/plot-deps'))
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    with (ROOT/'build/audio-response-final/response.csv').open() as f:curves=list(csv.DictReader(f))
    colors={'dsp':'#27678c','opl':'#bd662a','cms':'#3c865d'}
    fig,axes=plt.subplots(2,2,figsize=(12,8),layout='constrained');gain,approx,tones,alias=axes.flat
    for source in colors:
        selected=[r for r in curves if r['source']==source and r['setting']=='3' and r['grid_hz']=='384000' and r['pcm_hz']=='48000']
        hz=[float(r['hz']) for r in selected]
        gain.semilogx(hz,[float(r['gain_db']) for r in selected],label=source.upper(),color=colors[source],lw=2)
        approx.semilogx(hz,[float(r['error_db'])*1000 for r in selected],label=source.upper(),color=colors[source],lw=2)
    gain.set(title='Respuesta nominal completa · volumen 1',xlabel='Frecuencia (Hz)',ylabel='Ganancia (dB V/V)');gain.legend()
    approx.set(title='Aproximación temporal · rejilla uniforme',xlabel='Frecuencia (Hz)',ylabel='Diferencia frente a red continua (milésimas de dB)')
    tonal=[r for r in result['runs'] if 'gain_error_db' in r['analysis']]
    for source in colors:
        selected=[(i,r) for i,r in enumerate(tonal) if r['analysis']['source']==source]
        tones.scatter([i for i,r in selected],[r['analysis']['gain_error_db']*1000 for i,r in selected],color=colors[source],s=30,label=source.upper())
    tones.axhline(0,color='#999999',lw=.8);tones.set(title='24 tonos en RTL · 750 Hz y 18 kHz',xlabel='Ensayo (4 configuraciones × 6 tonos)',ylabel='Diferencia de ganancia (milésimas de dB)')
    aliases=[r for r in result['runs'] if 'difference_band_db_relative_midband_step' in r['analysis']]
    labels=[f"{r['clock_hz']/1e6:g} MHz\n{r['grid_hz']//1000}→{r['pcm_hz']//1000} kHz".replace('.',',') for r in aliases]
    alias.bar(labels,[r['analysis']['difference_band_db_relative_midband_step'] for r in aliases],color='#49677b')
    alias.axhline(-75,color='#b26044',ls='--',label='Umbral de ensayo −75 dB');alias.set_ylim(-105,-70)
    alias.set(title='Onda rápida sintética · error frente a red continua',ylabel='RMS en 20 Hz–18 kHz (dB ref. definida)');alias.legend(fontsize=9)
    for ax in axes.flat:ax.grid(alpha=.2)
    fig.suptitle('Caracterización de la cadena de audio',fontsize=16)
    fig.supxlabel('Mismo FIR en candidato y referencia · valores anteriores a PCM16 · tensiones de ingeniería.\nLa referencia de dB del error es el escalón CMS en banda media; no es SNR, dBFS ni una medida física.',fontsize=10)
    fig.savefig(path,dpi=150);plt.close(fig)

def main():
    folder=ROOT/'build/audio-response-final';result=read(folder/'result.json');identities(result)
    require(result['result']=='pass' and not result['probe'] and not result['rtl_changed'],'final unchanged-RTL characterization')
    require(result['source_hashes']==read(folder/'inputs.json')['source_hashes'],'matching final source manifest')
    for name,digest in result['tools'].items():require(sha(Path(name))==digest,'identified response tool')
    require(len(result['runs'])==28 and all(r['result']=='pass' for r in result['runs']),'twenty-eight positive runs')
    tones=[r for r in result['runs'] if 'gain_error_db' in r['analysis']];aliases=[r for r in result['runs'] if 'difference_band_db_relative_midband_step' in r['analysis']]
    from qualify_audio_response import CONFIGS
    require({(r['clock_hz'],r['grid_hz'],r['pcm_hz']) for r in result['runs']}==set(CONFIGS),'four declared RTL configurations')
    require(len(tones)==24 and len(aliases)==4 and sum(r['analysis']['frames'] for r in result['runs'])==131072,'response useful frame counts')
    require({r['name'] for r in result['negative_controls']}=={'duplicated-gain','wrong-timestamp'} and all(r['result']=='rejected' for r in result['negative_controls']),'specific analysis controls')
    require(sha(folder/'response.csv')==result['response_csv_sha256'],'sweep curve identity')
    evidence=ROOT/'docs/audio-response-evidence';evidence.mkdir(exist_ok=True);files={}
    def collect(source,name):
        require(name not in files,'unique collected artifact');shutil.copy2(source,evidence/name);files[name]=sha(evidence/name)
    for run in result['runs']:
        for name,digest in run['artifact_hashes'].items():
            source=folder/run['name']/name;require(sha(source)==digest,'response artifact identity');collect(source,run['name']+'-'+name)
    for compiled in sorted(folder.glob('compile-*')):
        for name in ('compile.log','build.log'):collect(compiled/name,compiled.name+'-'+name)
    for name in ('inputs.json','result.json','response.csv'):collect(folder/name,name)
    hf=ROOT/'build/hdl-audio-response';hdl=read(hf/'result.json');identities(hdl,'sources')
    require(hdl['result']=='pass' and len(hdl['tests'])==6 and sum(t['result']=='rejected' for t in hdl['tests'])==2,'fresh original regression and RTL negatives')
    for test in hdl['tests']:collect(hf/test['name']/'simulation.log','hdl-'+test['name']+'.log')
    collect(hf/'result.json','hdl.json')
    baseline=read(ROOT/'docs/audio-chain-validation.json');require(sha(ROOT/'docs/audio-chain-validation.json')==read(folder/'inputs.json')['area_validation_sha256'],'pinned previous area validation')
    area_pre=read(ROOT/'build/audio-chain-area-final/inputs.json');identities(area_pre)
    require(all(not x['manifest']['fitter_run'] and not x['manifest']['timing_closed'] for x in baseline['area'].values()),'area mapping scope')
    for key,item in baseline['area'].items():
        source_folder=ROOT/'build/audio-chain-area-final'/key
        for name,source in (('sources.json',source_folder/'sources.json'),('sb_audio_chain_area.map.summary',source_folder/'reports/sb_audio_chain_area.map.summary'),('sb_audio_chain_area.map.rpt',source_folder/'reports/sb_audio_chain_area.map.rpt')):
            evidence_name=key+'-'+name;require(sha(source)==baseline['evidence_hashes'][evidence_name],'reused area artifact unchanged')
        require(item['manifest']['sources']==area_pre['source_hashes'],'mapped source manifest');collect(source_folder/'reports/sb_audio_chain_area.map.summary',key+'-reused.map.summary')
    collect(ROOT/'build/audio-chain-area-final/inputs.json','reused-area-inputs.json')
    collect(ROOT/'docs/audio-chain-validation.json','reused-audio-chain-validation.json')
    inventory=read(ROOT/'docs/reference-inventory.json');require(len(inventory['files'])==53,'reference inventory count')
    for item in inventory['files']:require(sha(ROOT/'reference/snark-barker'/item['path'])==item['sha256'],'reference byte identity')
    image=ROOT/'outputs/Respuesta-Global-de-Audio.png';plot(image,result)
    magnitude=max(abs(r['analysis']['gain_error_db']) for r in tones);phase=max(abs(r['analysis']['phase_error_degrees']) for r in tones)
    band=max(r['analysis']['difference_band_db_relative_midband_step'] for r in aliases)
    maximum=max(r['analysis']['difference_max_volts'] for r in aliases)
    rows='\n'.join(f"| {r['clock_hz']/1e6:g} MHz | {r['grid_hz']//1000}→{r['pcm_hz']//1000} kHz | {r['analysis']['difference_band_db_relative_midband_step']:.2f} dB | {r['analysis']['difference_max_volts']*1e6:.3f} µV |" for r in aliases)
    report=ROOT/'outputs/Respuesta-Global-de-Audio.md'
    report.write_text(f'''# Respuesta global de audio

La cadena completa tiene ahora una caracterización de respuesta y una
comparación temporal con una referencia continua. No ha cambiado el RTL.

- **14.436 puntos**: 36 barridos de 20 Hz a 18 kHz, tres ramas, tres ajustes
  no nulos y las cuatro parejas 192/384→48/96 kHz.
- Diferencia máxima nominal frente a las redes continuas con el mismo FIR:
  **{result['sweep']['max_magnitude_error_db']:.6f} dB** y
  **{result['sweep']['max_phase_error_degrees']:.6f} grados**.
- **24 tonos en RTL** con ambos relojes: diferencias máximas de
  **{magnitude:.6f} dB** y **{phase:.5f} grados** respecto al modelo nominal.
- Otros **4 ensayos de onda cuadrada** comparan cada transición con seis
  estados continuos y el mismo FIR. En conjunto hay **131.072 muestras útiles**,
  además del arranque. Cada palabra PCM respeta el redondeo esperado.

![Caracterización global](Respuesta-Global-de-Audio.png)

La onda rápida sintética es de 6.991,2988 Hz, izquierda CMS activa y derecha
cero. La comparación se hace antes de PCM16. Su diferencia incluye alias,
aproximación temporal y error numérico; el peor RMS de banda es
**{band:.2f} dB** respecto al escalón CMS definido en banda media, y la mayor
diferencia instantánea es **{maximum*1e6:.3f} µV equivalentes**.

| Reloj | Rejilla→PCM | Diferencia RMS 20 Hz–18 kHz | Diferencia máxima |
|---|---|---|---|
{rows}

Estos dB no son SNR ni dBFS. Los bins de FFT tienen resolución de 5,859/11,719 Hz.
Las líneas plegadas seleccionadas se conservan en el JSON; las que se acercan
al paso Q28 están próximas al suelo aritmético. No certifican rechazo físico.
Los estímulos nuevos son eléctricos sintéticos: las pruebas previas con
firmware y motores nativos conservan su alcance, sin ampliar aquí su cobertura.

Pasan los controles que deben rechazar una ganancia duplicada y un tiempo
desplazado. La regresión original también pasa y rechaza sus dos mutantes RTL.
La escala PCM sigue en ±4 V de ensayo, con media unidad de error máximo de
61,035 µV. La calibración absoluta y relativa de los chips sigue pendiente.

**Área sin cambios:** audio propio estimado en 4.377–4.556 ALM, 35 DSP y
32.768 bits de RAM en Cyclone V; 13.707–14.320 LE en Cyclone IV E.
Se reutilizan los mapas con hashes coincidentes, sin MCU/ROM, motores OPL/CMS,
ISA ni máquina. Sigue siendo síntesis sin fitting ni cierre temporal.

Quedan transitorios y márgenes globales adicionales, calibración física y
casos pendientes de periféricos. La integración de máquina y la placa son
fases posteriores. El contrato, las limitaciones y la reproducción están en
docs/audio-response.md; hashes y trazas en audio-response-validation.json y
audio-response-evidence/. El paquete contiene fuentes y evidencia de este hito;
las trazas históricas se conservan en los paquetes anteriores. No incluye
firmware, referencias, herramientas ni productos de compilación.
''',encoding='utf-8')
    result.update(totals=dict(useful_tone_frames=98304,useful_square_frames=32768,useful_frames=131072,discarded_startup_frames=3584),
        maximum_rtl_tone_gain_error_db=magnitude,maximum_rtl_tone_phase_error_degrees=phase,worst_square_band_difference_db=band,
        reused_area_validation_sha256=sha(ROOT/'docs/audio-chain-validation.json'),area=baseline['area'],hdl_regression=hdl,
        reference_intact=True,evidence_hashes=files,documentation_sha256=sha(ROOT/'docs/audio-response.md'),packager_sha256=sha(Path(__file__)),plot_sha256=sha(image))
    validation=ROOT/'docs/audio-response-validation.json';validation.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    paths=[ROOT/n for n in ('README.md','LICENSE','.gitignore')]
    for directory in ('rtl','tests','tools','synth','LICENSES','config'):
        paths.extend(p for p in (ROOT/directory).rglob('*') if p.is_file() and '__pycache__' not in p.parts)
    paths.extend(p for p in (ROOT/'docs').iterdir() if p.is_file());paths.extend(p for p in evidence.iterdir() if p.is_file())
    archive=ROOT/'outputs/snark-barker-fpga-respuesta-audio.zip'
    notes='Source and documentation snapshot plus audio-response evidence only. Historical raw evidence folders are intentionally omitted to avoid duplicating earlier deliverables. Refer to earlier stage packages for those traces. Firmware, reference clones, tools, build products and FPGA programming files are excluded. Local runtime dependencies must be supplied as described in docs/. No board test, fitting or publication.\n'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('BUNDLE-NOTES.txt',notes)
        for p in sorted(paths):
            require(p.suffix.lower() not in ('.hex','.bin','.mem','.exe','.wav','.voc','.s16','.sof','.rbf','.uc','.zip','.pdf','.vvp'),'excluded payload '+str(p));z.write(p,p.relative_to(ROOT).as_posix())
        for p in (report,image):z.write(p,p.name)
    with zipfile.ZipFile(archive) as z:require(z.testzip() is None and not any(n.startswith(('reference/','work/','build/')) for n in z.namelist()),'archive integrity and scope exclusions')
    (ROOT/'outputs/SHA256SUMS-respuesta-audio.txt').write_text(''.join(f'{sha(p)}  {p.name}\n' for p in (archive,report,image,validation)),encoding='utf-8')
    print('PASS response package',archive.stat().st_size,'bytes; useful frames=131072')
if __name__=='__main__':main()
