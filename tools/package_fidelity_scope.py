#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Save architecture assessment and nominal calculations, without changing RTL."""
import csv,json,os,shutil,sys,zipfile
from pathlib import Path
from qualify_card import ROOT,sha,require

def read(path):return json.loads(path.read_text(encoding='utf-8'))

def main():
    folder=ROOT/'build/power-stage-final';result=read(folder/'result.json')
    require(result['result']=='pass' and not result['rtl_changed'] and not result['board_test'],'characterization scope')
    require(read(folder/'inputs.json')['source_hashes']==result['source_hashes'],'pre-run identities')
    for name,digest in result['source_hashes'].items():require(sha(ROOT/name)==digest,'source '+name)
    require(sha(folder/'response.csv')==result['response_sha256'],'response table identity')
    require(len(result['formula']['negative_controls'])==3 and all(r['result']=='rejected' for r in result['formula']['negative_controls']),'arithmetic negatives')
    # No new HDL results: verify the preceding implementation is still intact.
    for name in ('dac-volume-validation.json','dac-switched-validation.json','card-validation.json','opl-validation.json'):
        previous=read(ROOT/'docs'/name)
        for path,digest in previous['source_hashes'].items():require(sha(ROOT/path)==digest,'previous RTL/tool source '+path)
    sys.path.insert(0,str(ROOT/'work/plot-deps'))
    cache=ROOT/'work/scope-matplotlib';cache.mkdir(exist_ok=True);os.environ['MPLCONFIGDIR']=str(cache)
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    with (folder/'response.csv').open(newline='') as stream:rows=list(csv.DictReader(stream))
    hz=[float(r['hz']) for r in rows];gain=result['formula']['approximate_midband_db']
    fig,ax=plt.subplots(figsize=(10,5),layout='constrained')
    ax.semilogx(hz,[float(r['feedback_gain_db'])-gain for r in rows],ls='--',color='#687b88',label='Realimentación nominal, antes de C4')
    for key,label,color in [('out_4ohm_db','Carga supuesta de 4 Ω','#c46c29'),('out_8ohm_db','Carga supuesta de 8 Ω','#218c7c'),('out_10kohm_db','Carga supuesta de 10 kΩ','#286bbc')]:
        ax.semilogx(hz,[float(r[key])-gain for r in rows],label=label,color=color)
    ax.set(xlabel='Frecuencia (Hz)',ylabel='Respuesta relativa a la ganancia nominal (dB)',ylim=(-100,3),
        title='Caracterización aproximada: realimentación + C4, sin modelo de potencia')
    ax.grid(which='both',alpha=.2);ax.legend(loc='lower right')
    chart=ROOT/'outputs/FPGA-Audio-Cargas.png';fig.savefig(chart,dpi=150);plt.close(fig)
    evidence=ROOT/'docs/power-stage-evidence';evidence.mkdir(exist_ok=True)
    for name in ('inputs.json','result.json','response.csv'):shutil.copy2(folder/name,evidence/name)
    metadata=dict(result=result,chart_sha256=sha(chart),packager_sha256=sha(Path(__file__)),
        scope_sha256=sha(ROOT/'docs/fpga-fidelity-scope.md'),rtl_changed=False,new_synthesis_run=False,
        evidence_hashes={p.name:sha(p) for p in evidence.iterdir() if p.is_file()})
    (ROOT/'docs/power-stage-validation.json').write_text(json.dumps(metadata,indent=2)+'\n',encoding='utf-8')
    report=ROOT/'outputs/Que-Reproducir-en-FPGA.md'
    report.write_text((ROOT/'docs/fpga-fidelity-scope.md').read_text(encoding='utf-8')+'\n\n![Cargas y respuesta nominal](FPGA-Audio-Cargas.png)\n',encoding='utf-8')
    selected=[report,chart]+[ROOT/name for name in ('LICENSE','LICENSES/MIT.txt','config/fidelity-scope.json','docs/fpga-fidelity-scope.md','docs/power-stage-validation.json') if (ROOT/name).exists()]
    # Include the small authored analysis dependency closure, no external sources.
    selected += [ROOT/'tools'/name for name in ('characterize_power_stage.py','package_fidelity_scope.py','volume_reference.py','switched_reference.py','dac_volume_model.py','dac_switched_model.py','dac_linear_model.py','dac_topology.py','qualify_card.py','firmware_identity.py','build_cleanup.py')]
    selected += [ROOT/'docs/dac-volume-sources.json',ROOT/'docs/reference-inventory.json']+list(evidence.iterdir())
    archive=ROOT/'outputs/snark-barker-fpga-alcance-audio.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for path in selected:
            require(path.suffix not in ('.hex','.pdf','.exe','.sof','.rbf','.bin','.uc'),'excluded source')
            z.write(path,path.relative_to(ROOT).as_posix() if path.parent!=ROOT/'outputs' else path.name)
    with zipfile.ZipFile(archive) as z:require(z.testzip() is None and not any(n.startswith(('reference/','work/','build/')) for n in z.namelist()),'archive exclusions')
    (ROOT/'outputs/SHA256SUMS-alcance-audio.txt').write_text(''.join(f'{sha(p)}  {p.name}\n' for p in (report,chart,archive)),encoding='utf-8')
    print('PASS architecture package; previous measured sources unchanged; no new RTL or synthesis claim')
if __name__=='__main__':main()
