#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Recheck corrected CMS evidence and prepare an authored-source local archive."""
import csv,json,re,shutil,zipfile
from pathlib import Path
from qualify_card import ROOT,sha,require
from qualify_envelopes import analyze as envelopes
from qualify_opl import analyze as fm
from opl_context import inspect_context

def read(path):return json.loads(path.read_text(encoding='utf-8'))
def check_sources(result):
    for name,digest in result.get('source_hashes',result.get('sources',{})).items():
        require(sha(ROOT/name)==digest,'source hash: '+name)

def main():
    build=ROOT/'build';evidence=ROOT/'docs/envelopes-evidence';evidence.mkdir(exist_ok=True)
    collected={}
    def collect(source,name):
        require(name not in collected,'unique evidence name');target=evidence/name
        shutil.copy2(source,target);collected[name]=sha(target)
    core=build/'cms-corrected-source/saa1099.sv';correction=read(core.parent/'correction.json')
    require(sha(core)==correction['corrected_source_sha256'],'corrected core')
    require(sha(ROOT/'tools/prepare_cms_corrected.py')==correction['recipe_sha256'],'patch recipe')
    collect(core.parent/'correction.json','correction.json')
    matrices={}
    for name,expected in [('original',2048),('corrected',0)]:
        folder=build/('envelopes-'+name);result=read(folder/'result.json');check_sources(result)
        require({r['clock_hz'] for r in result['runs']}=={50000000,28125000},'envelope clocks')
        selected=ROOT/'reference/saa1099/saa1099.sv' if name=='original' else core
        require(result['sources'][str(selected.resolve())]==sha(selected),'selected envelope source')
        for run in result['runs']:
            path=folder/str(run['clock_hz'])/'trace.csv'
            require(sha(path)==run['trace_sha256'],'envelope trace hash')
            analysis=envelopes(path);require(analysis==run['analysis'],'envelope reanalysis')
            require(analysis['checked_steps']==16384 and analysis['mismatch_steps']==expected,'expected envelope mismatch count')
            require(analysis['mismatch_shapes']==([6] if expected else []),'only attack single affected')
            for file in ('trace.csv','simulation.log'):collect(path.parent/file,f'{name}-{run["clock_hz"]}-{file}')
        matrices[name]=result;collect(folder/'result.json',name+'-result.json')
    suites={}
    for name in ('cms','opl','area'):
        dirname=dict(cms='cms-corrected-regression',opl='cms-corrected-opl',area='cms-corrected-area')[name]
        folder=build/dirname;selection=read(folder/'selection.json')
        require(selection['result']=='pass' and selection['correction']==correction,'selected correction')
        require(selection['recipe_sha256']==sha(ROOT/'tools/corrected_cms_suite.py'),'selection recipe')
        require(selection['generated_recipe_sha256']==sha(folder/'selected_recipe.py'),'generated recipe')
        collect(folder/'selection.json',name+'-selection.json');suites[name]=selection
    cms_folder=build/'cms-corrected-regression/results';cms=read(cms_folder/'result.json');check_sources(cms)
    require(len(cms['runs'])==2 and len(cms['negative_controls'])==1,'CMS regression coverage')
    require(cms['source_hashes'][core.relative_to(ROOT).as_posix()]==sha(core),'CMS regression core')
    for run in cms['runs']:
        folder=cms_folder/str(run['clock_hz']);require(sha(folder/'trace.csv')==run['trace_sha256'],'CMS trace')
        collect(folder/'simulation.log',f'cms-{run["clock_hz"]}.log')
    collect(cms_folder/'negative-clock/simulation.log','cms-negative-clock.log');collect(cms_folder/'result.json','cms-result.json')
    opl_folder=build/'cms-corrected-opl/results';opl=read(opl_folder/'result.json');check_sources(opl)
    require(opl['result']=='pass' and len(opl['runs'])==4 and len(opl['peripherals'])==2,'card regression coverage')
    require(opl['source_hashes'][core.relative_to(ROOT).as_posix()]==sha(core),'card regression core')
    require(len(opl['negative_controls'])==3 and all(n['result']=='rejected' for n in opl['negative_controls']),'OPL negatives')
    _,context=inspect_context()
    require(context==opl['context'],'read-only OPL context')
    collect(opl_folder/'bus/simulation.log','opl-bus.log')
    for run in opl['runs']:
        name=f'{run["profile"]}-{run["clock_hz"]}';folder=opl_folder/name
        require(sha(folder/'trace.csv')==run['trace_sha256'] and fm(folder/'trace.csv',run['clock_hz'])==run['analysis'],'FM reanalysis')
        for file in ('trace.csv','simulation.log'):collect(folder/file,'opl-'+name+'-'+file)
    for run in opl['peripherals']:
        name='peripherals-'+run['profile'];folder=opl_folder/name
        require(sha(folder/'trace.csv')==run['trace_sha256'],'peripheral trace')
        with (folder/'trace.csv').open(newline='') as stream:rows=list(csv.DictReader(stream))
        values=lambda event:[int(r['value']) for r in rows if r['event']==event]
        require(values('adc_direct')==list(range(256)),'all direct ADC codes')
        require(values('adc_dma')==[0x35]+[0xca]*257+[128]*6+[0]*3+[255]*6,'all DMA bytes')
        require(values('midi_tx')==[144,225,37,74,111] and values('midi_rx_host')==list(range(0,256,17)),'MIDI order')
        for file in ('trace.csv','simulation.log'):collect(folder/file,'opl-'+name+'-'+file)
    for name in ('alias','ready','silence'):collect(opl_folder/('negative-'+name)/'simulation.log','opl-negative-'+name+'.log')
    collect(opl_folder/'result.json','opl-result.json')
    hdl_folder=build/'hdl-cms-corrected';hdl=read(hdl_folder/'result.json');check_sources(hdl)
    require(len(hdl['tests'])==6 and sum(t['result']=='rejected' for t in hdl['tests'])==2,'HDL regression')
    for run in hdl['tests']:collect(hdl_folder/run['name']/'simulation.log','hdl-'+run['name']+'.log')
    collect(hdl_folder/'result.json','hdl-result.json')
    area={}
    number=lambda pattern,text:int(re.search(pattern,text).group(1).replace(',',''))
    for name in ('cv','civ'):
        folder=build/'cms-corrected-area/results'/name;manifest=read(folder/'source_manifest.json')
        for path,digest in manifest['sources'].items():require(sha(ROOT/path)==digest,'area source '+path)
        require(manifest['sources'][core.relative_to(ROOT).as_posix()]==sha(core),'synthesized corrected core')
        require(manifest['context']==context and not manifest['fitter_run'] and not manifest['timing_closed'],'area scope/context')
        summary=(folder/'reports/sb_opl_area.map.summary').read_text();report=(folder/'reports/sb_opl_area.map.rpt').read_text()
        require('Successful' in summary and '276027' not in report,'synthesis without ambiguous RAM')
        if name=='civ':
            for bank in ('operator_out_mem','phase_acc_mem','feedback_mem'):
                require(any('Info (276006):' in line and bank in line and 'logic' in line for line in report.splitlines()),'logic bank '+bank)
        logic=number(r'Estimate of Logic utilization \(ALMs needed\)\s*;\s*([\d,]+)',report) if name=='cv' else number(r'Total logic elements\s*:\s*([\d,]+)',summary)
        area[name]=dict(logic=logic,unit='estimated ALM' if name=='cv' else 'LE',registers=number(r'Total registers\s*:\s*([\d,]+)',summary),manifest=manifest)
        for file in ('source_manifest.json','quartus.log'):collect(folder/file,name+'-'+file)
        for file in ('sb_opl_area.map.rpt','sb_opl_area.map.summary'):collect(folder/'reports'/file,name+'-'+file)
    analog_folder=build/'analog-stages';analog=read(analog_folder/'result.json')
    require(sha(ROOT/'tools/characterize_analog.py')==analog['authored_recipe_sha256'],'analog recipe')
    for name,digest in analog['source_hashes'].items():require(sha(ROOT/'reference/snark-barker'/name)==digest,'analog reference')
    require(sha(analog_folder/'dac-filter.csv')==analog['dac_filter']['trace_sha256'],'analog curve')
    for file in ('result.json','dac-filter.csv'):collect(analog_folder/file,'analog-'+file)
    inventory=read(ROOT/'docs/reference-inventory.json')
    for item in inventory['files']:require(sha(ROOT/'reference/snark-barker'/item['path'])==item['sha256'],'original reference')
    for name in ('card-validation.json','opl-validation.json','cms-validation.json'):check_sources(read(ROOT/'docs'/name))
    pdf=ROOT/'work/cms-research/saa1099-philips.pdf'
    require(sha(pdf)=='f235b939f72cb4eb3b8547fe27cdde51c17acfb41a84b55e29be3f7439f24c2e','consulted datasheet')
    result=dict(result='pass',correction=correction,envelopes=matrices,selections=suites,cms_regression=cms,
        opl_regression=opl,hdl_regression=hdl,area=area,analog_calculation=analog,evidence_hashes=collected,
        datasheet=dict(url='https://sam.speccy.cz/systech/saa-1099_data_sheet.pdf',sha256=sha(pdf),pages='13-15, Fig5g; 4-5'),
        original_reference_intact=True,external_sources_copied=False,board_test=False,
        authored_packager_sha256=sha(Path(__file__)))
    (ROOT/'docs/envelopes-validation.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    output=ROOT/'outputs';report=output/'CMS-Envolventes-y-Analogica.md'
    report.write_text('''# CMS corregido y base para el sonido analógico

18 de octubre de 2026. Se ha encontrado y corregido en una variante local el
ataque único del SAA1099: al terminar debe volver a cero, pero el núcleo fijado
mantenía el máximo. La corrección sigue la figura 5g de Philips/Mullard.
El original permanece intacto y se conserva para comparar.

- **512 configuraciones y 32.768 pasos estables por variante**, con ambos
  chips, grupos, relojes, resoluciones e inversión estéreo: 4.096 discrepancias
  en el original, todas en ataque único; **cero en la variante corregida**.
- Pasan tonos y ruido CMS, FM con ambos firmwares a 50 y 28,125 MHz, y captura
  DMA/MIDI con ambos firmwares a 50 MHz. Se detectan los seis controles negativos
  de las regresiones CMS, OPL e implementación original.
- La nueva síntesis del conjunto mantiene **4.404 ALM estimadas en Cyclone V**
  y **14.144 elementos lógicos en Cyclone IV**, sin la advertencia de RAM ambigua.
  Sigue pendiente fitting, temporización y contraste físico.
- Se han derivado las primeras ecuaciones del filtro del DAC y del mezclador:
  frecuencia natural ideal de 4.018,87 Hz y ganancias diferentes para DSP, OPL2
  y CMS. Son cálculos de etapas concretas; todavía no se aplican al audio RTL.

La prueba de envolventes excluye los primeros 64 pasos. Quedan por comprobar
el arranque y los cambios de control durante la reproducción, el espectro del
ruido, escalas y filtros completos, AGC, mute/volumen y comportamiento físico.
También quedan la calibración del gameport y pruebas dentro de una máquina
con CPU, DMA, PIC y drivers. No se ha instalado ni programado hardware.

El paquete incluye fuentes propias, receta de corrección y evidencias con
hashes. Excluye firmware, fuentes externas CMS/OPL2, documentos de terceros,
ejecutables y bitstreams. La selección corregida se prepara explícitamente;
las recetas históricas siguen compilando el núcleo original.

Detalles y reproducción en docs/envelopes.md y docs/analog-stages.md.
''',encoding='utf-8')
    require(area['cv']['logic']==4404 and area['civ']['logic']==14144,'report figures match measurements')
    paths=[ROOT/name for name in ('README.md','LICENSE','.gitignore')]
    for folder in ('rtl','tests','tools','synth','docs','LICENSES','config'):
        paths.extend(p for p in (ROOT/folder).rglob('*') if p.is_file() and '__pycache__' not in p.parts)
    archive=output/'snark-barker-fpga-cms-corregido.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for file in sorted(paths):
            require(file.suffix.lower() not in ('.hex','.bin','.mem','.exe','.wav','.voc','.s16','.sof','.rbf','.uc','.zip','.pdf'),'excluded file '+str(file))
            z.write(file,file.relative_to(ROOT).as_posix())
        z.write(report,'CMS-REPORT.md')
    with zipfile.ZipFile(archive) as z:
        require(z.testzip() is None,'archive integrity')
        require(not any(n.startswith(('reference/','work/','build/')) for n in z.namelist()),'exclude dependency trees')
        require(not any(Path(n).name=='saa1099.sv' for n in z.namelist()),'external CMS excluded')
    (output/'SHA256SUMS-cms-corregido.txt').write_text(f'{sha(archive)}  {archive.name}\n{sha(report)}  {report.name}\n',encoding='utf-8')
    print('PASS: envelope reanalysis, full regressions, source hashes, area, immutable references and archive exclusions')
    print(archive.name,archive.stat().st_size,'bytes')
if __name__=='__main__':main()
