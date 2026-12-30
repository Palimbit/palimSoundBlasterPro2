#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Deliver identified native-to-PCM tests, RAM contracts and composition area."""
import bisect,json,os,re,shutil,sys,zipfile
from pathlib import Path
from qualify_card import ROOT,sha,require
from package_opl_alignment import read,check
from opl_context import inspect_context
from qualify_audio_aperture import rows

def plot(path):
    os.environ['MPLCONFIGDIR']=str(ROOT/'work/audio-chain-matplotlib');sys.path.insert(0,str(ROOT/'work/plot-deps'))
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    p=ROOT/'build/audio-chain-final/creative-50000000-384000-48000';pcm=rows(p/'pcm.csv');fine=rows(p/'fine.csv')
    fig,(wave,tail)=plt.subplots(2,1,figsize=(12,8),layout='constrained')
    for key,label,color in (('left','PCM izquierda','#397aaa'),('right','PCM derecha','#d18a63')):
        wave.plot([r['frame']/48 for r in pcm],[r[key] for r in pcm],lw=.9,label=label,color=color)
    wave.set(xlabel='Tiempo desde la primera salida PCM (ms)',ylabel='Código PCM16',title='Firmware Creative en JT8051, FM y dos CMS · 50 MHz / 384→48 kHz')
    wave.legend();wave.grid(alpha=.2)
    selected=[r for r in fine if r['setting']==0];start=selected[0]['tag'];selected=selected[::8]
    for key,label,color in (('left','Red común izquierda','#397aaa'),('right','Red común derecha','#d18a63')):
        tail.plot([(r['tag']-start)/1536 for r in selected],[r[key]/(1<<28) for r in selected],label=label,lw=2,color=color)
    tail.set(xlabel='Tiempo con ajuste resistivo cero (ms)',ylabel='Voltios equivalentes de ensayo',title='Volumen cero: C1 conserva su carga y su cola')
    tail.legend();tail.grid(alpha=.2)
    fig.suptitle('Cadena de audio compuesta hasta PCM',fontsize=16)
    fig.supxlabel('Modelo ideal y escalas de ingeniería sin calibración física. PCM con FIR de 24 muestras de retardo de grupo.\nPunto incremental anterior a potencia; no es una medición del conector S1.',fontsize=10)
    fig.savefig(path,dpi=150);plt.close(fig)

def ram_parameters(text,side):
    marker=f'; Parameter Settings for Inferred Entity Instance: sb_audio_decimator:fir|altsyncram:history_{side}_rtl_0 ;'
    require(text.count(marker)==1,'one composite FIR RAM section');section=text.split(marker,1)[1].split('Note: In order',1)[0]
    return {k.strip():v.strip() for k,v in re.findall(r'^;\s*([A-Z][A-Z0-9_]*)\s*;\s*([^;\n]+)\s*;',section,re.M)}

def main():
    folder=ROOT/'build/audio-chain-final';result=read(folder/'result.json');check(result);pre=read(folder/'inputs.json')
    require(result['result']=='pass' and result['source_hashes']==pre['source_hashes'] and result['output_chain_complete'],'identified native chain')
    require(not any(result[k] for k in ('integrated_in_card','board_test','fitter_run','firmware_distributed')),'local functional scope')
    _,external=inspect_context();require(external==result['external_context'],'read-only OPL identities')
    for n,h in result['jt8051']['sources'].items():require(sha(ROOT/'reference/jtcores'/n)==h,'JT source identity')
    for n,h in result['jt8051']['generated'].items():require(sha(ROOT/'build/mcu-deps'/n)==h,'JT generated identity')
    require(result['firmware_hashes']==pre['firmware_hashes'] and result['firmware_hashes']==dict(creative=sha(ROOT/'work/firmware-compare/sbv202.hex'),anchor=sha(ROOT/'reference/snark-barker/firmware/sb.hex')),'private firmware identities')
    positive=[r for r in result['runs'] if r['result']=='pass'];negative=[r for r in result['runs'] if r['result']=='rejected']
    expected={(p,c,g,h) for p in ('creative','anchor') for c in (50000000,28125000) for g in (192000,384000) for h in (48000,96000)}
    require(len(positive)==16 and {(r['profile'],r['clock_hz'],r['rate'],r['pcm_hz']) for r in positive}==expected,'sixteen native configurations')
    require({r['name'] for r in negative}=={'creative-negative-foh','creative-negative-capacitor','creative-negative-pcm-gain'},'three chain controls')
    evidence=ROOT/'docs/audio-chain-evidence';evidence.mkdir(exist_ok=True);files={}
    def collect(source,name):
        require(name not in files,'unique evidence');shutil.copy2(source,evidence/name);files[name]=sha(evidence/name)
    for run in result['runs']:
        p=folder/run['name']
        for name,digest in run['artifact_hashes'].items():require(sha(p/name)==digest,'native artifact');collect(p/name,run['name']+'-'+name)
        if run['result']=='pass':
            a=run['analysis'];require(all(a[k] for k in ('exact_native_sources','exact_shared_states','exact_fir','exact_pcm','all_volume_settings','warm_dsp_reset_preserves_audio_epoch')),'chain coverage')
            marks=rows(p/'markers.csv');starts=[m['cycle'] for m in marks];settings=(3,2,1,0,3,2,1,3)
            for frame in rows(p/'fine.csv'):
                capture=frame['cycle']-13;stage=bisect.bisect_right(starts,capture)-1
                require(stage>=0 and frame['setting']==settings[stage],'external volume captured at request and held during MAC')
        else:
            require(run['assertion'] in (p/'analysis.log').read_text(),'specific rejection');mutant=folder/run['compile_name']/('sb_audio_chain.sv' if 'pcm-gain' in run['name'] else 'sb_audio_output.sv')
            require(sha(mutant)==run['mutant_sha256'],'mutant identity');collect(mutant,run['name']+'-mutant.sv')
    for name in sorted({r['compile_name'] for r in result['runs']}):
        for log in ('compile.log','build.log'):collect(folder/name/log,name+'-'+log)
    for name in ('inputs.json','result.json'):collect(folder/name,'native-'+name)
    cf=ROOT/'build/audio-chain-contract-final';contract=read(cf/'result.json');check(contract)
    require(contract['result']=='pass' and contract['source_hashes']==read(cf/'inputs.json')['source_hashes'] and len(contract['runs'])==2,'four-state corrected chain contract')
    for run in contract['runs']:
        log=(cf/run['name']/'simulation.log').read_text();require('stereo_frames=320' in log and 'reset_history=1 tag_fault=1 busy_fault=1' in log,'clip and restart coverage')
        for n,h in run['artifact_hashes'].items():require(sha(cf/run['name']/n)==h,'contract artifact');collect(cf/run['name']/n,'contract-'+run['name']+'-'+n)
    for name in ('inputs.json','result.json'):collect(cf/name,'contract-'+name)
    old_ram=read(ROOT/'build/audio-decimator-ram-final/result.json');check(old_ram)
    require(old_ram['result']=='pass' and sha(Path(old_ram['external_model_path']))==old_ram['external_model_sha256'],'reused unchanged vendor RAM contract')
    collect(ROOT/'build/audio-decimator-ram-final/result.json','reused-ram-contract.json')
    area_folder=ROOT/'build/audio-chain-area-final';area_pre=read(area_folder/'inputs.json');check(area_pre);area={}
    number=lambda pattern,text:int(re.search(pattern,text).group(1).replace(',',''))
    for target in ('cv','civ'):
        for clock in (50000000,28125000):
            key=f'{target}-{clock}-384000';p=area_folder/key;manifest=read(p/'sources.json');check(manifest)
            require(manifest['sources']==area_pre['source_hashes'] and manifest['top']=='sb_audio_chain' and manifest['clock_hz']==clock and manifest['output_hz']==384000 and manifest['pcm_hz']==48000,'area parameters and hashes')
            require(not any(manifest[k] for k in ('fitter_run','timing_closed','board_test')),'mapping scope')
            summary=p/'reports/sb_audio_chain_area.map.summary';report=p/'reports/sb_audio_chain_area.map.rpt';small=summary.read_text();text=report.read_text();require('Successful' in small and '276027' not in text,'successful unambiguous map')
            logic=number(r'Estimate of Logic utilization \(ALMs needed\)\s*;\s*([\d,]+)',text) if target=='cv' else number(r'Total logic elements\s*:\s*([\d,]+)',small)
            mult=number(r'Total DSP Blocks\s*:\s*([\d,]+)',small) if target=='cv' else number(r'Embedded Multiplier 9-bit elements\s*:\s*([\d,]+)',small)
            memory=number(r'Total (?:block )?memory bits\s*:\s*([\d,]+)',small);require(memory==32768,'only stereo FIR RAM')
            params={}
            for side in ('left','right'):
                parameters=ram_parameters(text,side);expected_ram=old_ram['contracts'][target+'-8']['parameters'][side]
                require(all(parameters[k]==v for k,v in expected_ram.items()),'composite RAM matches verified read contract');params[side]=expected_ram
            area[key]=dict(logic=logic,logic_unit='estimated ALM' if target=='cv' else 'LE',registers=number(r'Total registers\s*:\s*([\d,]+)',small),multipliers=mult,multiplier_unit='DSP block' if target=='cv' else '9-bit element',memory_bits=memory,ram_parameters=params,manifest=manifest)
            for source in (p/'sources.json',p/'quartus.log',summary,report):collect(source,key+'-'+source.name)
    collect(area_folder/'inputs.json','area-inputs.json')
    hf=ROOT/'build/hdl-audio-chain-final';hdl=read(hf/'result.json');check(hdl);require(hdl['result']=='pass' and len(hdl['tests'])==6 and sum(t['result']=='rejected' for t in hdl['tests'])==2,'original regression')
    for test in hdl['tests']:collect(hf/test['name']/'simulation.log','hdl-'+test['name']+'.log')
    collect(hf/'result.json','hdl.json')
    for name in ('native-dsp-audio-validation.json','opl-alignment-validation.json','cms-complex-validation.json','cms-prefilter-validation.json','audio-aperture-validation.json','audio-decimator-validation.json','audio-normalize-validation.json','mixer-equiv-validation.json','dac-volume-validation.json','dac-switched-validation.json','opl-validation.json','cms-validation.json','card-validation.json'):
        old=read(ROOT/'docs'/name);check(old)
        for item in old.get('area',{}).values():
            if 'manifest' in item:check(item['manifest'])
    inventory=read(ROOT/'docs/reference-inventory.json');require(len(inventory['files'])==53,'reference count')
    for item in inventory['files']:require(sha(ROOT/'reference/snark-barker'/item['path'])==item['sha256'],'reference byte identity')
    total={key:sum(r['analysis'][key] for r in positive) for key in ('fine_frames','coarse_frames','pcm_frames','dma_bytes')}
    require(total==dict(fine_frames=1572864,coarse_frames=262144,pcm_frames=73728,dma_bytes=2048),'complete chain totals')
    image=ROOT/'outputs/Cadena-de-Audio-PCM.png';plot(image)
    report=ROOT/'outputs/Cadena-de-Audio-hasta-PCM.md';cv=[x for k,x in area.items() if k.startswith('cv-')];civ=[x for k,x in area.items() if k.startswith('civ-')]
    span=lambda xs,key:f'{min(x[key] for x in xs):,}–{max(x[key] for x in xs):,}'.replace(',','.')
    error=max(r['analysis']['output_max_error_volts'] for r in positive)
    report.write_text(f'''# Cadena local de audio hasta PCM

Las tres fuentes ya atraviesan suma, volumen y acoplamiento común, FIR y PCM16.
La red común trabaja a 1,536 MHz antes de reducir tasa. Se conservan las cargas
de los condensadores y se aplican las ganancias de mezcla una sola vez.

Pasan **73.728 muestras PCM**, **1.572.864 pasos rápidos** y **2.048 bytes DMA**
comprobados contra P1: 16 combinaciones de Creative/Anchor, 50/28,125 MHz,
192/384 kHz y salida 48/96 kHz. Los estados, FIR y palabras PCM coinciden
exactamente con los modelos enteros. El error de la nueva etapa frente a
su modelo flotante alcanza {error*1e6:.4f} µV equivalentes en estos estímulos;
no es una medición física ni una cota global de alias o fidelidad de tarjeta.

![PCM y carga retenida con volumen cero](Cadena-de-Audio-PCM.png)

Se prueban cuatro fracciones resistivas de volumen, mute y reset DSP con las
otras fuentes activas. El banco de cuatro estados comprueba además saturación
PCM positiva/negativa, cancelación de cálculos, reinicio con historia FIR antigua
y salida cero, tags y presión de entrada. Se detectó y corrigió un operando
antiguo tras reset; los resultados entregados corresponden al RTL corregido.
Se rechazan tres errores deliberados y pasa la regresión original con negativos.

**Área conjunta del audio propio, a 384→48 kHz:** {span(cv,'logic')} ALM y
{cv[0]['multipliers']} DSP en Cyclone V; {span(civ,'logic')} LE y
{civ[0]['multipliers']} multiplicadores de 9 bits en Cyclone IV E. Usa 32.768 bits
de RAM FIR. No incluye MCU/ROM, motores OPL/CMS, ISA ni máquina; es síntesis
sin fitting ni cierre temporal. Las RAM coinciden con el contrato previamente
ensayado y no presentan el aviso 276027.

El FIR introduce 24 muestras de retardo de grupo. En 48 kHz su banda especificada
llega a 18 kHz. PCM usa ±4 V equivalentes por defecto; las escalas OPL/CMS y el
giro del volumen siguen pendientes de calibración física. El mute es ideal y
no se modela la potencia del TEA2025B. Es el punto incremental anterior a
potencia, no el conector S1 de la placa original.

Quedan la caracterización global de audio, calibración y casos pendientes de
periféricos. La integración de máquina, fitting y placa son fases posteriores.

Contrato y reproducción: docs/audio-chain.md. Evidencia y hashes:
docs/audio-chain-validation.json y audio-chain-evidence/. Bloques propios MIT;
banco con MCU/OPL/CMS GPL-3.0-or-later. El paquete excluye firmware, referencias,
herramientas y bitstreams. No se publica ni se programa ninguna placa.
''',encoding='utf-8')
    result.update(totals=total,external_volume_capture_checked=True,contract_validation=contract,area=area,reused_ram_validation_sha256=sha(ROOT/'build/audio-decimator-ram-final/result.json'),hdl_regression=hdl,evidence_hashes=files,
        previous_sources_unchanged=True,reference_intact=True,documentation_sha256=sha(ROOT/'docs/audio-chain.md'),packager_sha256=sha(Path(__file__)),plot_sha256=sha(image))
    (ROOT/'docs/audio-chain-validation.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    paths=[ROOT/n for n in ('README.md','LICENSE','.gitignore')]
    for directory in ('rtl','tests','tools','synth','docs','LICENSES','config'):paths.extend(p for p in (ROOT/directory).rglob('*') if p.is_file() and '__pycache__' not in p.parts)
    archive=ROOT/'outputs/snark-barker-fpga-cadena-audio-pcm.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for p in sorted(paths):
            require(p.suffix.lower() not in ('.hex','.bin','.mem','.exe','.wav','.voc','.s16','.sof','.rbf','.uc','.zip','.pdf','.vvp'),'excluded '+str(p));z.write(p,p.relative_to(ROOT).as_posix())
        for p in (report,image):z.write(p,p.name)
    with zipfile.ZipFile(archive) as z:require(z.testzip() is None and not any(n.startswith(('reference/','work/','build/')) for n in z.namelist()),'archive integrity and exclusions')
    (ROOT/'outputs/SHA256SUMS-cadena-audio-pcm.txt').write_text(''.join(f'{sha(p)}  {p.name}\n' for p in (archive,report,image)),encoding='utf-8')
    print('PASS audio chain package',total,archive.stat().st_size,'bytes')
if __name__=='__main__':main()
