#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Package independent AGC evidence, excluding all vendor models and runtimes."""
import csv,json,os,shutil,sys,zipfile
from pathlib import Path
from qualify_card import ROOT,sha,require
from mic_reference import verify

def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sources(hashes):
    for name,digest in hashes.items():require(sha(ROOT/name)==digest,'AGC source identity '+name)
def trace(p):
    with p.open() as f:return [{k:float(v) for k,v in r.items()} for r in csv.DictReader(f)]

def plot(path,result):
    os.environ['MPLCONFIGDIR']=str(ROOT/'work/agc-matplotlib');sys.path.insert(0,str(ROOT/'work/plot-deps'))
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,axes=plt.subplots(2,2,figsize=(12,8),layout='constrained');wave,env,dc,shunt=axes.flat
    folder=ROOT/'build/agc-spice-final';colors=['#386f8e','#ba784b','#688a66']
    labels={'assumed':'SPICE: supuestos anteriores','vendor':'SPICE: variante Diotec','assumed-open':'SPICE: T2 abierto'}
    for name,color in zip(labels,colors):
        data=trace(folder/name/'trace.csv');part=[r for r in data if .18<=r['time_seconds']<=.185]
        wave.plot([r['time_seconds']*1000 for r in part],[r['microphone_volts'] for r in part],label=labels[name],lw=1,color=color)
        if name!='assumed-open':env.plot([r['time_seconds']*1000 for r in data],[r['envelope_volts'] for r in data],label=labels[name],color=color,lw=1)
    ours=trace(ROOT/'build/mic-model-final/nominal-assumptions.csv');part=[r for r in ours if .18<=r['time_seconds']<=.185]
    wave.plot([r['time_seconds']*1000 for r in part],[r['microphone_volts'] for r in part],color='#222222',ls=':',lw=1,label='Ecuaciones propias previas')
    wave.set(title='Señal de 1 kHz: cambios AC y de continua',xlabel='Tiempo (ms)',ylabel='Salida (V)');wave.legend(fontsize=8)
    env.set(title='Carga y retorno de C39',xlabel='Tiempo (ms)',ylabel='Envolvente (V)');env.legend(fontsize=8)
    names=['assumed','vendor','assumed-open','vendor-open'];means=[next(r for r in result['runs'] if r['name']==n)['analysis']['high_mean_volts'] for n in names]
    dc.bar(range(4),means,color=['#386f8e','#ba784b','#8cabbc','#c9a98d']);dc.axhline(5*39/139,color='#555555',ls='--',label='Polarización nominal')
    dc.set(xticks=range(4),xticklabels=['Supuestos\nactivo','Diotec\nactivo','Supuestos\nT2 abierto','Diotec\nT2 abierto'],ylabel='Media entre 180 y 220 ms (V)',title='La variante de modelo cambia el punto de trabajo');dc.legend(fontsize=8)
    sensitivity=trace(ROOT/'build/agc-shunt-final/response.csv')
    for resistance in (10000,1000,100,10):
        r=[r for r in sensitivity if abs(r['shunt_ohms']-resistance)<.1];shunt.semilogx([v['hz'] for v in r],[v['change_db'] for v in r],label=f'{resistance:g} Ω')
    shunt.set(title='C38 = 10 µF: shunt resistivo linealizado',xlabel='Frecuencia (Hz)',ylabel='Cambio respecto a T2 abierto (dB)');shunt.legend(fontsize=8)
    for ax in axes.flat:ax.grid(alpha=.2)
    fig.suptitle('AGC: contraste independiente del modelo y sensibilidad del circuito',fontsize=15)
    fig.supxlabel('Amplificadores ideales aproximados; modelos de semiconductor sin calibrar a la tarjeta.\nLa concordancia numérica no acredita la compresión física. AGC RTL e integración siguen pendientes.',fontsize=10)
    fig.savefig(path,dpi=150);plt.close(fig)

def main():
    folder=ROOT/'build/agc-spice-final';result=read(folder/'result.json');sources(result['source_hashes'])
    require(result['result']=='pass' and not result['probe'] and len(result['runs'])==8 and len(result['negative_controls'])==3,'full independent AGC qualification')
    require(all(r['result']=='rejected' for r in result['negative_controls']),'three topology/reference controls')
    require(read(folder/'inputs.json')['source_hashes']==result['source_hashes'],'SPICE inputs match')
    research=ROOT/'work/agc-research';acquisition=read(research/'acquisition.json');require(acquisition['source_sha256']==sha(ROOT/'tools/acquire_agc_spice.py'),'acquisition source identity')
    for name,digest in result['runtime_hashes'].items():require(sha(research/name)==digest,'runtime identity')
    require(sha(research/'ngspice/Spice64/bin/ngspice_con.exe')==result['engine_sha256'],'engine identity')
    for name,item in result['vendor_models'].items():require(sha(research/name)==item['sha256'],'local-only manufacturer model')
    evidence=ROOT/'docs/agc-spice-evidence';evidence.mkdir(exist_ok=True);files={};transformed={}
    def collect(source,name,sanitize=False):
        require(name not in files,'unique AGC evidence');dest=evidence/name
        if sanitize:
            data=source.read_text();clean='\n'.join('[Local vendor model source omitted; see file hash in manifest]' if line.lstrip().startswith('.model ') else line for line in data.splitlines())+'\n';dest.write_text(clean,encoding='utf-8')
            transformed[name]=dict(original_sha256=sha(source),transformation='Omit elaborated vendor model source line; retain diagnostics and ignored parameter warnings.')
        else:shutil.copy2(source,dest)
        files[name]=sha(dest)
    for name in ('inputs.json','result.json','engine-version.txt'):collect(folder/name,'spice-'+name)
    collect(research/'acquisition.json','acquisition.json')
    for run in result['runs']:
        for name,digest in run['artifact_hashes'].items():
            p=folder/run['name']/name;require(sha(p)==digest,'identified SPICE artifact');collect(p,run['name']+'-'+name,sanitize=name=='engine.log' and run['parameters'].get('vendor',False))
    shunt_folder=ROOT/'build/agc-shunt-final';shunt=read(shunt_folder/'result.json');sources(shunt['source_hashes']);require(shunt['result']=='pass' and shunt['points']==404,'independent shunt characterization')
    require(sha(shunt_folder/'response.csv')==shunt['response_sha256'],'shunt curve identity');collect(shunt_folder/'response.csv','shunt-response.csv');collect(shunt_folder/'result.json','shunt-result.json')
    require(verify()==result['reference']==shunt['reference'],'unchanged circuit/reference')
    hfolder=ROOT/'build/hdl-agc-spice-final';hdl=read(hfolder/'result.json');sources(hdl['sources']);require(hdl['result']=='pass' and len(hdl['tests'])==6 and sum(r['result']=='rejected' for r in hdl['tests'])==2,'fresh HDL regression')
    collect(hfolder/'result.json','hdl-result.json')
    for run in hdl['tests']:
        for name in ('build.log','simulation.log'):collect(hfolder/run['name']/name,'hdl-'+run['name']+'-'+name)
    baseline_path=ROOT/'docs/mic-input-validation.json';baseline=read(baseline_path);sources(baseline['source_hashes']);require(sha(ROOT/'docs/mic-input.md')==baseline['documentation_sha256'],'historical microphone contract unchanged')
    collect(baseline_path,'reused-mic-input-validation.json')
    for name,digest in baseline['evidence_hashes'].items():
        if name.startswith(('cv-','civ-')):
            p=ROOT/'docs/mic-input-evidence'/name;require(sha(p)==digest,'historical mic map identity');collect(p,'reused-'+name)
    previous=read(ROOT/'build/mic-model-final/result.json');sources(previous['source_hashes'])
    require(sha(ROOT/'build/mic-model-final/nominal-assumptions.csv')==previous['runs'][0]['csv_sha256'],'prior model plot identity');collect(ROOT/'build/mic-model-final/nominal-assumptions.csv','prior-authored-model.csv')
    image=ROOT/'outputs/AGC-Contraste-Independiente.png';plot(image,result)
    metrics=result['metrics'];table='\n'.join(f"| {r['name']} | {r['analysis']['high_ac_rms_volts']:.6f} | {r['analysis']['high_mean_volts']:.6f} | {r['analysis']['final_envelope_volts']:.6f} |" for r in result['runs'] if r['name'] in ('assumed','vendor','assumed-open','vendor-open'))
    report=ROOT/'outputs/AGC-Contraste-Independiente.md'
    report.write_text(f'''# AGC: contraste independiente

Las ecuaciones propias concuerdan con una red nodal independiente en
**ngspice 47**: diferencia máxima **{metrics['authored_vs_spice_max_volts']*1000:.3f} mV**
en 600 ms con la hipótesis anterior de semiconductores. El criterio es 2 mV;
incluye discretización y aproximaciones declaradas, no una tolerancia física.
Se ejecutan ocho variantes, incluidos refinamiento, T2 abierto y dos redes
deliberadamente alteradas. Tres referencias/topologías incorrectas se rechazan.

![Contraste y sensibilidad](AGC-Contraste-Independiente.png)

| Modelo | RMS AC 180–220 ms (V) | Media 180–220 ms (V) | Envolvente final (V) |
|---|---:|---:|---:|
{table}

El cambio AC frente a su variante con T2 abierto es
**{metrics['assumed_ac_change_db']:+.4f} dB** con los supuestos previos y
**{metrics['vendor_ac_change_db']:+.4f} dB** con la variante Diotec.
Estos resultados de un estímulo no acreditan una curva de compresión real.
Las diferencias máximas al reducir el paso SPICE de 1 a 0,25 µs son
{metrics['assumed_refinement_max_volts']*1000:.3f} y {metrics['vendor_refinement_max_volts']*1000:.3f} mV.

Se explica la sensibilidad mediante 404 puntos de la red linealizada:
con C38=10 µF, un shunt fijo de 1 kΩ sólo cambia −0,00132 dB a 1 kHz;
harían falta unos 15,94 Ω para media potencia bajo esas hipótesis.
Cambiar C38 a 10 nF da una red distinta y se rechaza, sin cambiar la tarjeta.

Los modelos de fabricante ayudan a contrastar, pero el 2N3904 publicado
no fija BR y conserva el predeterminado 1 de SPICE. Siguen pendientes los
parámetros inversos del transistor original, el LM324 y el contraste físico.
**El AGC aún no tiene RTL ni integración con el comparador MCU.**
No se sustituye por un compresor genérico. El previo lineal y su área anterior
siguen intactos; no hay nueva síntesis, fitting, carga de placa o firmware.
La regresión digital se repite y rechaza sus dos controles negativos.

Fuentes primarias, ecuaciones y reproducción: docs/agc-spice.md.
Evidencia y hashes: docs/agc-spice-validation.json y agc-spice-evidence/.
Se usan amplificadores ideales aproximados, punto DC precargado, rampas de
entrada de 1 ns y regularización de diodos. La importación ignora parámetros
de clasificación/ruptura explícitamente registrados. La entrega excluye los
modelos de fabricante, simulador, referencia y firmware; fuentes nuevas MIT.
''',encoding='utf-8')
    manifest=dict(result='pass',spice=result,shunt=shunt,hdl_regression=hdl,reused_linear_area=baseline['area'],reused_validation_sha256=sha(baseline_path),
        source_hashes={**result['source_hashes'],**shunt['source_hashes'],**hdl['sources']},evidence_hashes=files,sanitized_logs=transformed,
        documentation_sha256=sha(ROOT/'docs/agc-spice.md'),packager_sha256=sha(Path(__file__)),plot_sha256=sha(image),rtl_changed=False,nonlinear_agc_rtl=False,original_card_calibration=False,board_test=False,fitter_run=False)
    dest=ROOT/'docs/agc-spice-validation.json';dest.write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
    paths=[ROOT/n for n in ('README.md','LICENSE','.gitignore')]
    for directory in ('rtl','tests','tools','synth','LICENSES','config'):paths.extend(p for p in (ROOT/directory).rglob('*') if p.is_file() and '__pycache__' not in p.parts)
    paths.extend(p for p in (ROOT/'docs').iterdir() if p.is_file());paths.extend(evidence/n for n in files)
    archive=ROOT/'outputs/snark-barker-fpga-agc-contraste.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('BUNDLE-NOTES.txt','Source/documentation snapshot and independent AGC evidence only. No new RTL or silicon calibration. Historical evidence remains in older bundles. Excludes all vendor model files, runtime, firmware, reference and board programming files. Vendor diagnostic logs omit model source lines; transformations and original hashes are recorded.\n')
        for p in sorted(paths):
            require(p.suffix.lower() not in ('.hex','.bin','.mem','.uc','.exe','.dll','.lib','.wav','.voc','.s16','.sof','.rbf','.pdf','.vvp','.zip','.7z'),'excluded AGC payload');z.write(p,p.relative_to(ROOT).as_posix())
        for p in (report,image):z.write(p,p.name)
    with zipfile.ZipFile(archive) as z:require(z.testzip() is None and not any(n.startswith(('reference/','work/','build/')) for n in z.namelist()),'AGC archive integrity and exclusions')
    (ROOT/'outputs/SHA256SUMS-agc-contraste.txt').write_text(''.join(f'{sha(p)}  {p.name}\n' for p in (archive,report,image,dest)),encoding='utf-8');print('PASS AGC package',archive.stat().st_size,'bytes',metrics)
if __name__=='__main__':main()
