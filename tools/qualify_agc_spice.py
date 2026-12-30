#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent SPICE microphone network; vendor models stay local and excluded."""
import argparse,csv,json,math,os,re,subprocess
from pathlib import Path
from qualify_card import ROOT,require,sha
from mic_reference import verify
from mic_model import np,BIAS,Agc

RESEARCH=ROOT/'work/agc-research'
ENGINE=RESEARCH/'ngspice/Spice64/bin/ngspice_con.exe'
VENDOR={
 '2n3904-2n3904_spice.lib':('https://diotec.com/request/spice/2n3904.zip','585faaf7d06eb2888f62e18cd8b4c2d3593e255923eff1451a77c70251882053'),
 '1n4148-1n4148_spice.lib':('https://diotec.com/request/spice/1n4148.zip','f48fd3b8722660f0dc06039a58b67a6b6423628b10276128246971aa5b78be47')}
ENGINE_ARCHIVE=('https://downloads.sourceforge.net/project/ngspice/ng-spice-rework/47/ngspice-47_64.7z','59225971bd68cdd1199443649aa4615a9e6d684933f205ab49006a3942518f5a')

def stimulus(folder,duration,hz=1000):
    data=['0 0']
    for k in range(1,round(duration*48000)+1):
        t=k/48000;old=(.003 if (k-1)/48000<.02 or (k-1)/48000>=.22 else .04)*math.sin(2*math.pi*hz*(k-1)/48000)
        u=(.003 if t<.02 or t>=.22 else .04)*math.sin(2*math.pi*hz*k/48000)
        data.extend((f'{t-1e-9:.15g} {old:.15g}',f'{t:.15g} {u:.15g}'))
    (folder/'input.pwl').write_text('Vinput mic 0 PWL(\n'+'\n'.join('+ '+r for r in data)+'\n+ )\n',encoding='ascii')

def deck(duration,*,vendor=False,off=False,c38='10u',maxstep=1e-6,reverse=False):
    # This is an authored nodal transcription, not the state equations.
    # Ideal op amp approached with 1e6 V/V; no rail or slew model.
    models='\n'.join('.include "'+(RESEARCH/n).as_posix()+'"' for n in VENDOR) if vendor else '.model qtest NPN(IS=1e-14 BF=100 BR=1 TNOM=26.85)'
    transistor=('* T2 open' if off else ('XT2 t base 0 2N3904' if vendor else 'QT2 t base 0 qtest'))
    if reverse and not off:transistor=transistor.replace('t base 0','0 base t')
    diodes='XD1 0 clamp 1N4148\nXD2 anode env 1N4148' if vendor else 'BD1 0 clamp I=max(0,v(0,clamp)-0.6)*10\nBD2 anode env I=max(0,v(anode,env)-0.6)*10\nRleak1 0 clamp 1e12\nRleak2 anode env 1e12'
    return f'''Authored Snark Barker microphone topology, ideal op amps
* SPDX-License-Identifier: GPL-3.0-or-later
* Vendor includes are local only. This is not a measured card model.
.options reltol=1e-6 abstol=1e-12 vntol=1e-9 method=gear maxord=2
.temp 26.85
.param pi=3.141592653589793
.include input.pwl
C30 mic p0 10u
R7 p0 a 68k
R6 a b 68k
R5 b 0 470k
C31 a buf 1n
C32 b 0 330p
Ebuffer buf 0 b 0 1
R8 buf t 10k
C38 t n {c38}
Vbias bias 0 {BIAS:.16g}
Eamplifier out 0 bias n 1e6
R9 out n 470k
C41 out n 47p
Vplus plus 0 5
Rbodge plus out 4.7k
C40 out pump 100u
R15 pump clamp 470
R16 pump anode 470
{diodes}
C39 env 0 10u
R17 env base 33k
{transistor}
{models}
.control
set noaskquit
set num_threads=1
set numdgt=15
set wr_singlescale
set wr_vecnames
tran {1/192000:.16g} {duration:.16g} 0 {maxstep:.16g}
linearize v(out) v(env) v(base) v(t) v(b)
wrdata samples.txt v(out) v(env) v(base) v(t) v(b)
quit
.endc
.end
'''

def read_samples(path):
    data=np.loadtxt(path,skiprows=1);require(data.shape[1]==6 and np.isfinite(data).all(),'SPICE finite six-column trace');return data

def summarize(data,duration):
    high=data[(data[:,0]>=min(.18,duration*.7)) & (data[:,0]<min(.22,duration*.95))];low=data[data[:,0]>=duration-.04]
    require(len(high)>100,'SPICE high window');rms=lambda x:float(np.sqrt(np.mean((x-x.mean())**2)))
    return dict(rows=len(data),high_ac_rms_volts=rms(high[:,1]),high_mean_volts=float(high[:,1].mean()),high_envelope_volts=float(high[:,2].mean()),
        low_mean_volts=float(low[:,1].mean()),final_envelope_volts=float(data[-1,2]),min_output_volts=float(data[:,1].min()),max_output_volts=float(data[:,1].max()))

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--probe',action='store_true');a=p.parse_args()
    out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'local output');out.mkdir(parents=True,exist_ok=False)
    sources=[Path(__file__)]+[ROOT/'tools'/n for n in ('acquire_agc_spice.py','mic_model.py','mic_reference.py','qualify_card.py','audio_output_model.py','dac_switched_model.py','dac_volume_model.py','dac_linear_model.py','switched_reference.py','dac_topology.py')]
    before={p.relative_to(ROOT).as_posix():sha(p) for p in sources};reference=verify()
    for name,(_,digest) in VENDOR.items():require(sha(RESEARCH/name)==digest,'unmodified vendor model '+name)
    acquisition=json.loads((RESEARCH/'acquisition.json').read_text(encoding='utf-8'))
    require(acquisition['source_sha256']==sha(ROOT/'tools/acquire_agc_spice.py'),'acquisition source')
    runtime=acquisition['records']['runtime']
    for name,digest in runtime.items():require(sha(RESEARCH/name)==digest,'pinned runtime '+name)
    duration=.12 if a.probe else .6
    cases=[('assumed',{}),('vendor',dict(vendor=True))]
    if not a.probe:cases += [('assumed-open',dict(off=True)),('vendor-open',dict(vendor=True,off=True)),('assumed-fine',dict(maxstep=.25e-6)),('vendor-fine',dict(vendor=True,maxstep=.25e-6)),('diagnostic-small-C38',dict(c38='10n')),('diagnostic-reversed-T2',dict(reverse=True))]
    env=os.environ.copy();env['SPICE_SCRIPTS']=str(RESEARCH/'ngspice/Spice64/share/ngspice/scripts');runs=[];datasets={}
    version=subprocess.run([str(ENGINE),'--version'],capture_output=True,text=True,check=True).stdout;(out/'engine-version.txt').write_text(version,encoding='utf-8')
    inputs=dict(source_hashes=before,engine_sha256=sha(ENGINE),runtime_hashes=runtime,vendor_models={n:dict(url=u,sha256=h) for n,(u,h) in VENDOR.items()},engine_archive=dict(url=ENGINE_ARCHIVE[0],sha256=ENGINE_ARCHIVE[1]),reference=reference,
        numerical_approximations=dict(op_amp_open_loop_gain=1e6,input_transition_seconds=1e-9,assumed_diode_on_ohms=.1,assumed_diode_off_ohms=1e12,method='gear2',temperature_celsius=26.85),
        compatibility='ngbehavior=lt, unmodified vendor includes; rating/breakdown parameters listed per run when ignored')
    (out/'inputs.json').write_text(json.dumps(inputs,indent=2)+'\n',encoding='utf-8')
    for name,kwargs in cases:
        folder=out/name;folder.mkdir();stimulus(folder,duration);(folder/'mic.cir').write_text(deck(duration,**kwargs),encoding='ascii');print('SPICE',name,flush=True)
        with (folder/'engine.log').open('w') as log:code=subprocess.run([str(ENGINE),'-n','-D','ngbehavior=lt','-b','mic.cir'],cwd=folder,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=180).returncode
        log=(folder/'engine.log').read_text();require(code==0 and 'No. of Data Rows' in log and 'doAnalyses: TRAN' not in log and (folder/'samples.txt').exists(),'SPICE completed '+name+' '+log[-2500:])
        data=read_samples(folder/'samples.txt');require(data[-1,0]>duration-2/192000,'full SPICE duration');datasets[name]=data
        ignored=sorted(set(re.findall(r'unrecognized parameter \(([^)]+)\)',log)))
        require(set(ignored)<=({'vpk','iave','bvcbo','bvbe'} if kwargs.get('vendor') else set()),'known-only ignored model parameters')
        summary=summarize(data,duration)
        with (folder/'trace.csv').open('w',newline='') as f:
            w=csv.writer(f);w.writerow(('time_seconds','microphone_volts','envelope_volts','base_volts','collector_volts','buffer_volts'));w.writerows(data[::16])
        runs.append(dict(name=name,parameters=kwargs,analysis=summary,ignored_model_parameters=ignored,artifact_hashes={p.name:sha(p) for p in folder.iterdir() if p.suffix in ('.cir','.csv','.log','.pwl')}))
        (out/'checkpoint.json').write_text(json.dumps(dict(**inputs,runs=runs),indent=2)+'\n',encoding='utf-8')
    # Compare the prior equations at the same exact input endpoints. The
    # SPICE device uses physical VT at 300 K, instead of rounded 25.85 mV.
    agc=Agc(192000,vt=8.617333262145e-5*300);ours=[]
    for i in range(round(duration*192000)):
        k=i*48000//192000;t=k/48000;u=(.003 if t<.02 or t>=.22 else .04)*math.sin(2*math.pi*1000*k/48000);ours.append(agc.tick(u))
    ts=np.arange(1,len(ours)+1)/192000;spice=datasets['assumed'];difference=np.array(ours)-np.interp(ts,spice[:,0],spice[:,1]);error=float(np.max(abs(difference)))
    require(error<.002,'independent SPICE vs authored equations (2mV finite-grid criterion)')
    metrics=dict(authored_vs_spice_max_volts=error,comparison_criterion_volts=.002)
    negatives=[]
    if not a.probe:
        for base in ('assumed','vendor'):
            normal=datasets[base];fine=datasets[base+'-fine'];d=float(np.max(abs(normal[:,1]-np.interp(normal[:,0],fine[:,0],fine[:,1]))));require(d<.0005,'SPICE timestep refinement');metrics[base+'_refinement_max_volts']=d
            on=next(r for r in runs if r['name']==base)['analysis'];off=next(r for r in runs if r['name']==base+'-open')['analysis'];metrics[base+'_ac_change_db']=20*math.log10(on['high_ac_rms_volts']/off['high_ac_rms_volts'])
        require(abs(next(r for r in runs if r['name']=='diagnostic-small-C38')['analysis']['high_ac_rms_volts']-next(r for r in runs if r['name']=='assumed')['analysis']['high_ac_rms_volts'])>.05,'C38 topology diagnostic distinguishes altered network')
        for name in ('diagnostic-small-C38','diagnostic-reversed-T2','assumed-open'):
            wrong=datasets[name];error_wrong=float(np.max(abs(np.array(ours)-np.interp(ts,wrong[:,0],wrong[:,1]))))
            require(error_wrong>.002,'AGC negative exceeds the same comparison bound')
            negatives.append(dict(name=name,result='rejected',assertion='independent SPICE vs authored equations',max_difference_volts=error_wrong,criterion_volts=.002))
    require(before=={p.relative_to(ROOT).as_posix():sha(p) for p in sources},'SPICE sources unchanged')
    result=dict(**inputs,result='pass',probe=a.probe,runs=runs,metrics=metrics,negative_controls=negatives,nonlinear_agc_rtl=False,original_card_calibration=False,fitter_run=False,board_test=False,firmware_used=False,
        scope='Independent SPICE equation/topology check with ideal amplifiers. Vendor model variant is not validation of original silicon; vendor files excluded from package.')
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8');print('PASS AGC SPICE',metrics,flush=True)
if __name__=='__main__':main()
