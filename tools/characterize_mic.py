#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verified linear transfer and explicitly assumed nonlinear AGC experiments."""
import argparse,csv,json,math
from pathlib import Path
from qualify_card import ROOT,sha,require
from mic_reference import verify
from mic_model import np,system,impedance,Agc,BIAS,adc

def check_linear(omit_loading=False,omit_feedback_cap=False):
    worst=0.;records=[]
    for shunt in (0.,.001,.1):
        a,b=system(shunt)
        for hz in np.geomspace(.01,100000,501):
            direct=np.linalg.solve(2j*np.pi*hz*np.eye(5)-a,b)[-1]
            independent=impedance(float(hz),shunt)
            if omit_loading:independent*=1+(68000+68000)/470000
            if omit_feedback_cap:independent*=1+2j*np.pi*hz*470000*47e-12
            worst=max(worst,abs(direct-independent));records.append(dict(hz=float(hz),shunt_siemens=shunt,gain_db=float(20*np.log10(abs(direct))),phase_degrees=float(np.angle(direct,deg=True))))
    require(worst<1e-10,'microphone state vs nodal impedance')
    return worst,records

def check_jacobian():
    m=Agc(192000);worst=0.
    for x in ([.01,.7,1.4,.2,.45],[-.01,-1.,1.4,.5,.5],[.02,2.,.8,.6,.55]):
        x=np.array(x);f,j=m.flow(x,.01);numeric=np.zeros_like(j)
        for col in range(5):
            step=np.zeros(5);step[col]=1e-7;numeric[:,col]=(m.flow(x+step,.01)[0]-m.flow(x-step,.01)[0])/(2e-7)
        worst=max(worst,float(np.max(abs(numeric-j)/np.maximum(abs(j),1e-5))))
    require(worst<1e-5,'AGC analytic vs numerical KCL Jacobian');return worst

def experiment(rate,params,duration=.6):
    m=Agc(rate,**params);n=round(duration*rate);output=np.zeros((n,5));peak_residual=0.
    for i in range(n):
        k=i*48000//rate;t=k/48000;amplitude=.003 if t<.02 or t>=.22 else .04;u=amplitude*math.sin(2*math.pi*1000*k/48000)
        y=m.tick(u);output[i]=[y,m.x[3],m.x[4],m.x[0],BIAS+m.pre.state[4]]
    high=output[round(.18*rate):round(.22*rate)];low=output[round(.55*rate):];rms=lambda y:float(np.sqrt(np.mean((y-y.mean())**2)))
    return output,dict(rate_hz=rate,parameters=params,max_newton_iterations=m.maximum_iterations,high_window_ac_gain_change_db=float(20*np.log10(rms(high[:,0])/rms(high[:,4]))),
        high_window_output_mean_volts=float(high[:,0].mean()),high_window_envelope_volts=float(high[:,1].mean()),low_window_output_mean_volts=float(low[:,0].mean()),
        late_envelope_volts=float(output[-1,1]),minimum_output_volts=float(output[:,0].min()),maximum_output_volts=float(output[:,0].max()),
        adc_range_exceeded_samples=int(np.sum((output[:,0]<0)|(output[:,0]>255*(25/2304)))),scope='Uncalibrated piecewise-diode/Ebers-Moll reference, ideal op amps and precharged DC point; not original AGC fidelity.')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--probe',action='store_true');a=p.parse_args();out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'local output');out.mkdir(parents=True,exist_ok=False)
    tracked=[ROOT/'tools'/n for n in ('characterize_mic.py','mic_model.py','mic_reference.py','switched_reference.py','dac_topology.py','qualify_card.py','audio_output_model.py','dac_volume_model.py','dac_switched_model.py','dac_linear_model.py')];before={p.relative_to(ROOT).as_posix():sha(p) for p in tracked}
    reference=verify();linear,records=check_linear();jac=check_jacobian();(out/'inputs.json').write_text(json.dumps(dict(source_hashes=before,reference=reference),indent=2)+'\n',encoding='utf-8')
    with (out/'response.csv').open('w',encoding='utf-8',newline='') as f:w=csv.DictWriter(f,fieldnames=list(records[0]));w.writeheader();w.writerows(records)
    negatives=[]
    for name,args in (('ignore-follower-loading',(True,False)),('ignore-C41',(False,True))):
        try:check_linear(*args)
        except RuntimeError as exc:require(str(exc)=='microphone state vs nodal impedance','specific mic formula rejection');negatives.append(dict(name=name,result='rejected',assertion=str(exc)))
        else:raise RuntimeError('mic formula negative must fail')
    runs=[];coarse=None;convergence=[]
    scenarios=[('nominal-assumptions',192000,{})]
    if not a.probe:scenarios += [('diode-045',192000,dict(vd=.45)),('diode-075',192000,dict(vd=.75)),('reverse-gain-10',192000,dict(br=10.)),('reverse-gain-50',192000,dict(br=50.)),('refine-384',384000,{}),('refine-768',768000,{})]
    for name,rate,params in scenarios:
        print('MODEL AGC',name,flush=True);data,summary=experiment(rate,params);path=out/(name+'.csv')
        with path.open('w',encoding='utf-8',newline='') as f:
            w=csv.writer(f);w.writerow(('time_seconds','microphone_volts','envelope_volts','base_volts','collector_volts','agc_off_volts'))
            for i in range(15,len(data),16):w.writerow([(i+1)/rate,*map(float,data[i])])
        if name=='nominal-assumptions':coarse=data
        if name.startswith('refine'):
            aligned=data[rate//192000-1::rate//192000];difference=float(np.max(abs(aligned[:,0]-coarse[:,0])));convergence.append(dict(rate_hz=rate,difference_from_192000_max_volts=difference))
        runs.append(dict(name=name,analysis=summary,csv_sha256=sha(path)))
        (out/'checkpoint.json').write_text(json.dumps(dict(source_hashes=before,runs=runs),indent=2)+'\n',encoding='utf-8')
    # Nonlinear parameters are not fitted by numerical convergence. Report the
    # differences; do not claim a hardware error tolerance from this experiment.
    require(before=={p.relative_to(ROOT).as_posix():sha(p) for p in tracked},'mic model sources unchanged')
    result=dict(result='pass',probe=a.probe,source_hashes=before,reference=reference,linear_impedance_max_error=linear,nonlinear_jacobian_max_relative_error=jac,
        response_sha256=sha(out/'response.csv'),runs=runs,negative_controls=negatives,nonlinear_refinement=convergence,
        bias_volts=BIAS,nominal_quiet_adc=adc(0),gain_at_1000_hz=abs(impedance(1000)),
        bias_rc_seconds=(39000*100000/139000)*.1e-6,nominal_R17_C39_seconds=33000*10e-6,
        semiconductor_assumptions=dict(diode_drop_volts=.6,transistor_is_a=1e-14,beta_forward=100,beta_reverse=1,thermal_volts=.02585),
        datasheet_sources=[dict(url='https://www.ti.com/lit/ds/symlink/lm324.pdf',revision='SLOS066AE, September 2025',sections=['5','6.7']),dict(url='https://www.ti.com/lit/an/sloa277b/sloa277b.pdf',revision='SLOA277B, July 2023',sections=['4.3','4.4','5.2']),dict(url='https://www.onsemi.com/download/data-sheet/pdf/2n3904-d.pdf',sections=['on characteristics','typical performance']),dict(url='https://www.vishay.com/docs/81857/1n4148.pdf',sections=['electrical characteristics'])],
        datasheet_parameters_fitted=False,nonlinear_agc_rtl=False,board_test=False,firmware_used=False)
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8');print('PASS mic mathematical characterization',flush=True)
if __name__=='__main__':main()
