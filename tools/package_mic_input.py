#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Package microphone evidence with explicit T2-open RTL/uncalibrated AGC scope."""
import csv,json,os,re,shutil,sys,zipfile
from pathlib import Path
from qualify_card import ROOT,sha,require
from qualify_mic_linear import analyze,rows
from mic_model import emit
from mic_reference import verify

def read(p):return json.loads(p.read_text(encoding='utf-8'))
def check_sources(values):
    for name,digest in values.items():require(sha(ROOT/name)==digest,'mic source identity '+name)
def metric(text,label):
    m=re.search(r';\s*'+re.escape(label)+r'\s*;\s*([\d,]+)\s*;',text)
    require(m is not None,'area metric '+label);return int(m[1].replace(',',''))

def plot(path,model,area):
    os.environ['MPLCONFIGDIR']=str(ROOT/'work/mic-matplotlib');sys.path.insert(0,str(ROOT/'work/plot-deps'))
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    with (ROOT/'build/mic-model-final/response.csv').open() as f:response=[{k:float(v) for k,v in r.items()} for r in csv.DictReader(f)]
    fig,axes=plt.subplots(2,2,figsize=(12,8),layout='constrained');freq,wave,envelope,sensitivity=axes.flat
    r=[r for r in response if r['shunt_siemens']==0 and 20<=r['hz']<=20000]
    freq.semilogx([v['hz'] for v in r],[v['gain_db'] for v in r],color='#386f8e');freq.set(title='Previo ideal con T2 abierto',xlabel='Frecuencia (Hz)',ylabel='Ganancia (dB)')
    data=[r for r in rows(ROOT/'build/mic-linear-qualified/50000000/trace.csv') if r['epoch']==0][::48]
    wave.plot([r['tag']/1536 for r in data],[r['volts']/(1<<28) for r in data],lw=.7,color='#386f8e',label='Voltios antes de cuantizar')
    wave.axhline(0,color='#ba784b',ls='--');wave.axhline(255*2912711/(1<<28),color='#ba784b',ls='--',label='Rango ADC nominal')
    wave.set(title='Señales sintéticas y sobrecarga en RTL',xlabel='Tiempo representado (ms)',ylabel='Salida del previo (V)');wave.legend(fontsize=8)
    for name,label in (('nominal-assumptions','betaR supuesto = 1'),('reverse-gain-50','betaR supuesto = 50')):
        with (ROOT/'build/mic-model-final'/(name+'.csv')).open() as f:r=list(csv.DictReader(f))
        envelope.plot([float(v['time_seconds'])*1000 for v in r],[float(v['envelope_volts']) for v in r],label=label,lw=1)
    envelope.set(title='AGC numérico: envolvente sin calibrar',xlabel='Tiempo (ms)',ylabel='Tensión de C39 (V)');envelope.legend(fontsize=8)
    runs=model['runs'][:5];labels=['Supuestos\nbase','VD\n0,45 V','VD\n0,75 V','betaR\n10','betaR\n50']
    sensitivity.bar(range(5),[r['analysis']['high_window_output_mean_volts'] for r in runs],color='#7e9eaf')
    sensitivity.axhline(model['bias_volts'],color='#ba784b',ls='--',label='Polarización con T2 abierto')
    sensitivity.set(xticks=range(5),xticklabels=labels,ylabel='Media de salida (V)',title='Sensibilidad a supuestos de semiconductor');sensitivity.legend(fontsize=8)
    for ax in axes.flat:ax.grid(alpha=.2)
    fig.suptitle('Entrada de micrófono: previo implementado, AGC pendiente de contraste',fontsize=15)
    fig.supxlabel('Modelos ideales con condensadores precargados. AGC exploratorio, sin RTL ni certificación física.\nPrevio aislado: ≈930 ALM y 22 DSP en Cyclone V; sin RAM, fitting o integración de tarjeta.',fontsize=10)
    fig.savefig(path,dpi=150);plt.close(fig)

def main():
    evidence=ROOT/'docs/mic-input-evidence';evidence.mkdir(exist_ok=True);files={};sources={}
    def collect(p,name):
        require(name not in files,'unique mic evidence');shutil.copy2(p,evidence/name);files[name]=sha(evidence/name)
    def verified_result(folder,label):
        result=read(folder/'result.json');require(result['result']=='pass','passing '+label);check_sources(result['source_hashes']);sources.update(result['source_hashes'])
        for name,digest in result.get('tools',{}).items():require(sha(Path(name))==digest,'tool '+label)
        collect(folder/'result.json',label+'-result.json')
        if (folder/'inputs.json').exists():
            require(read(folder/'inputs.json')['source_hashes']==result['source_hashes'],'input manifest '+label);collect(folder/'inputs.json',label+'-inputs.json')
        return result
    require((ROOT/'rtl/analog/sb_mic_linear_coeffs.svh').read_text(encoding='utf-8')==emit(),'generated mic coefficients')
    linear_folder=ROOT/'build/mic-linear-qualified';linear=verified_result(linear_folder,'linear')
    require(not linear['probe'] and len(linear['runs'])==4,'full linear qualification')
    four_folder=ROOT/'build/mic-four-state-qualified';four=verified_result(four_folder,'four-state');require(len(four['runs'])==2,'both four-state clocks')
    for folder,result,label in ((linear_folder,linear,'linear'),(four_folder,four,'four-state')):
        positives=[r for r in result['runs'] if r['result']=='pass'];require({r['clock_hz'] for r in positives}=={50000000,28125000},'clock coverage '+label)
        for run in result['runs']:
            for name,digest in run['artifact_hashes'].items():
                p=folder/run['name']/name;require(sha(p)==digest,'artifact '+label);collect(p,label+'-'+run['name']+'-'+name)
            if run['result']=='pass':require(analyze(folder/run['name'],run['clock_hz'])==run['analysis'],'reproduced '+label)
            else:
                require(run['result']=='rejected','negative rejected');p=folder/run['name']/'sb_mic_linear.sv';require(sha(p)==run['mutant_sha256'],'mutant source');collect(p,run['name']+'-mutant.sv')
    require({r['name'] for r in linear['runs'] if r['result']=='rejected'}=={'negative-retention','negative-bias'},'two mic RTL controls')
    model_folder=ROOT/'build/mic-model-final';model=verified_result(model_folder,'model');require(not model['probe'] and len(model['runs'])==7 and len(model['negative_controls'])==2,'full model characterization')
    require(sha(model_folder/'response.csv')==model['response_sha256'],'response identity');collect(model_folder/'response.csv','model-response.csv')
    for run in model['runs']:
        p=model_folder/(run['name']+'.csv');require(sha(p)==run['csv_sha256'],'AGC experiment identity');collect(p,'model-'+p.name)
    opened=verified_result(ROOT/'build/mic-open-transistor-final','open-transistor')
    area_folder=ROOT/'build/mic-linear-area-final';area=[]
    for target in ('cv','civ'):
        for clock in (50000000,28125000):
            folder=area_folder/f'{target}-{clock}';manifest=read(folder/'sources.json');check_sources(manifest['sources']);sources.update(manifest['sources'])
            require(not manifest['fitter_run'] and not manifest['timing_closed'] and manifest['top']=='sb_mic_linear' and manifest['clock_hz']==clock,'isolated map scope')
            report=(folder/'reports/sb_mic_linear_area.map.rpt').read_text();require('276027' not in report and 'Analysis & Synthesis Status : Successful' in (folder/'reports/sb_mic_linear_area.map.summary').read_text(),'successful unambiguous map')
            for p in (folder/'sources.json',folder/'quartus.log',folder/'reports/sb_mic_linear_area.map.rpt',folder/'reports/sb_mic_linear_area.map.summary'):collect(p,folder.name+'-'+p.name)
            a=dict(target=target,clock_hz=clock,registers=metric(report,'Total registers'),memory_bits=metric(report,'Total block memory bits' if target=='cv' else 'Total memory bits'))
            if target=='cv':a.update(estimated_alm=metric(report,'Estimate of Logic utilization (ALMs needed)'),dsp_blocks=metric(report,'Total DSP Blocks'))
            else:a.update(logic_elements=metric(report,'Total logic elements'),multiplier_9bit_elements=metric(report,'Embedded Multiplier 9-bit elements'))
            require(a['memory_bits']==0,'no mic RAM');area.append(a)
    hfolder=ROOT/'build/hdl-mic-linear-final';hdl=read(hfolder/'result.json');check_sources(hdl['sources']);sources.update(hdl['sources'])
    require(hdl['result']=='pass' and len(hdl['tests'])==6 and sum(r['result']=='rejected' for r in hdl['tests'])==2,'original regression controls')
    collect(hfolder/'result.json','hdl-result.json')
    for run in hdl['tests']:
        for name in ('build.log','simulation.log'):collect(hfolder/run['name']/name,'hdl-'+run['name']+'-'+name)
    baseline=read(ROOT/'docs/card-validation.json')
    for name,digest in baseline['source_hashes'].items():
        if name.startswith(('rtl/','reference/')):require(sha(ROOT/name)==digest,'historical production identity')
    reference=verify();require(reference==model['reference'],'same circuit provenance')
    image=ROOT/'outputs/Entrada-de-Microfono.png';plot(image,model,area)
    maxerror=max(r['analysis']['max_numeric_error_volts'] for r in linear['runs'] if r['result']=='pass')
    table='\n'.join(f"| {r['target'].upper()} | {r['clock_hz']/1e6:g} | {r.get('estimated_alm',r.get('logic_elements'))} | {r['registers']} | {r.get('dsp_blocks',r.get('multiplier_9bit_elements'))} |" for r in area)
    report=ROOT/'outputs/Entrada-de-Microfono.md'
    report.write_text(f'''# Entrada de micrófono

Se implementa el **filtro y amplificador ideal con T2 abierto**, aislado.
Pasan ambos relojes con Verilator e Icarus: **266.240 ventanas** entre los cuatro
ensayos, estados enteros y códigos ADC exactos respecto a la referencia.
La diferencia máxima frente al cálculo flotante es **{maxerror*1e6:.3f} µV**
en los estímulos probados. Silencio nominal: **129**, con 1,402878 V de sesgo.
Se comprueban recorte y reinicio; dos mutantes RTL son rechazados.
La regresión original también pasa con sus controles negativos.

![Previo y sensibilidad del AGC](Entrada-de-Microfono.png)

Se contrastan 17 grupos de conexiones esquema/PCB, valores con BOM y los
53 archivos intactos de referencia. Se registra la resistencia añadida de
4,7 kΩ entre U5.4 y U5.14. La ganancia total a 1 kHz es 36,474 V/V.
La solución de estados concuerda con una solución nodal independiente en
1.503 puntos; los controles que omiten carga o C41 se rechazan.

El **AGC aún no está implementado en RTL**. Su modelo no lineal usa parámetros
supuestos; siete escenarios muestran sensibilidad a diodos/transistor y
desplazamientos de continua. El cambio AC es pequeño en esta prueba y no
acredita la compresión original. El Jacobiano y el caso de transistor abierto
se comprueban numéricamente; eso no calibra los semiconductores.

| FPGA | Reloj MHz | ALM estimadas / LE | Registros | DSP / multiplicadores 9 bits |
|---|---:|---:|---:|---:|
{table}

Cero bits de RAM. Área del **previo aislado incluido el promediador**,
sin AGC, MCU, ROM, OPL, CMS, ISA o plataforma. Analysis & Synthesis,
sin fitting, Fmax, pruebas físicas o área total de tarjeta.

El próximo paso es contrastar el AGC y después integrar el previo con el
comparador MCU manteniendo las decisiones SAR de ambas ROM. Faltan modelos
de límites y distorsión de amplificador, impedancia/calibración de micrófono,
rampa de alimentación y backend de captura de la plataforma. Los estados
actuales parten de condensadores precargados. No hay programación de placa.

Contrato, ecuaciones, fuentes primarias y reproducción: docs/mic-input.md.
Hashes y evidencia: docs/mic-input-validation.json y mic-input-evidence/.
Fuentes nuevas MIT; licencias anteriores preservadas. El paquete excluye
firmware, referencia, herramientas ejecutables y productos de programación.
''',encoding='utf-8')
    validation=dict(result='pass',source_hashes=sources,linear=linear,four_state=four,model=model,open_transistor=opened,area=area,hdl_regression=hdl,reference_intact=True,
        nonlinear_agc_rtl=False,integrated_with_adc=False,firmware_used=False,fitter_run=False,timing_closed=False,board_test=False,
        evidence_hashes=files,documentation_sha256=sha(ROOT/'docs/mic-input.md'),packager_sha256=sha(Path(__file__)),plot_sha256=sha(image))
    dest=ROOT/'docs/mic-input-validation.json';dest.write_text(json.dumps(validation,indent=2)+'\n',encoding='utf-8')
    paths=[ROOT/n for n in ('README.md','LICENSE','.gitignore')]
    for directory in ('rtl','tests','tools','synth','LICENSES','config'):paths.extend(p for p in (ROOT/directory).rglob('*') if p.is_file() and '__pycache__' not in p.parts)
    paths.extend(p for p in (ROOT/'docs').iterdir() if p.is_file());paths.extend(evidence/n for n in files)
    archive=ROOT/'outputs/snark-barker-fpga-microfono.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('BUNDLE-NOTES.txt','Source/documentation snapshot and microphone evidence only. Linear T2-open RTL; uncalibrated nonlinear reference, no AGC RTL or ADC integration. Historical raw evidence remains in earlier bundles. No firmware, external cores, executables, board files, fitting or publication.\n')
        for p in sorted(paths):
            require(p.suffix.lower() not in ('.hex','.bin','.mem','.uc','.exe','.wav','.voc','.s16','.sof','.rbf','.pdf','.vvp','.zip'),'excluded payload');z.write(p,p.relative_to(ROOT).as_posix())
        for p in (report,image):z.write(p,p.name)
    with zipfile.ZipFile(archive) as z:require(z.testzip() is None and not any(n.startswith(('reference/','work/','build/')) for n in z.namelist()),'mic archive identity and exclusions')
    (ROOT/'outputs/SHA256SUMS-microfono.txt').write_text(''.join(f'{sha(p)}  {p.name}\n' for p in (archive,report,image,dest)),encoding='utf-8')
    print('PASS microphone package',area,archive.stat().st_size,'bytes')
if __name__=='__main__':main()
