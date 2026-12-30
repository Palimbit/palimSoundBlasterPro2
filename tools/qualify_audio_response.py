#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Whole-path synthetic response and residual-alias qualification, no firmware."""
import argparse,csv,json,math,os,subprocess
from pathlib import Path
from qualify_card import ROOT,sha,require
from build_cleanup import remove_compiler_cache
from audio_response_model import np,FAST,SOURCES,response,characterize,continuous_system,fir_coefficients
from audio_output_model import system as output_system

CONFIGS=((50000000,384000,48000),(28125000,192000,48000),(50000000,192000,96000),(28125000,384000,96000))

def load(path):
    with path.open() as f:return [{k:int(v) for k,v in row.items()} for row in csv.DictReader(f)]

def write_csv(path,rows):
    with path.open('w',newline='',encoding='utf-8') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)

def fit(t,y,f,other=()):
    a,b,c=output_system(3);slow=sorted(float(p.real) for p in np.linalg.eigvals(a) if -100<p.real<0)
    basis=[np.sin(2*np.pi*f*t),np.cos(2*np.pi*f*t),np.ones(len(t))]+[np.exp(p*(t-t[0])) for p in slow]
    for hz in other:basis += [np.sin(2*np.pi*hz*t),np.cos(2*np.pi*hz*t)]
    design=np.array(basis).T;q,_,rank,_=np.linalg.lstsq(design,y,rcond=None)
    require(rank==len(basis),'full-rank transient-aware tone fit')
    return complex(q[1],-q[0]),float(np.sqrt(np.mean((y-design@q)**2)))

def tone_input(source,f,clock):
    # Complex amplitude of the clock-held input, including quantization and hold.
    if source=='dsp':
        period=clock//math.gcd(math.gcd(clock,f),48000);n=np.arange(math.ceil(period*48000/clock))
        start=(n*clock+47999)//48000;stop=np.minimum(((n+1)*clock+47999)//48000,period)
        s=64*np.sin(2*np.pi*f*n/48000);codes=128+np.sign(s)*np.floor(abs(s)+.5)
        level=codes*(5/2700)*1500/256
        return complex(2/(period/clock)*np.sum(level*(np.exp(-2j*np.pi*f*start/clock)-np.exp(-2j*np.pi*f*stop/clock)))/(2j*np.pi*f))
    period=clock//math.gcd(clock,f);t=(np.arange(period)+.5)/clock
    v=.5*np.sin(2*np.pi*f*t)-(.5 if source=='cms' else 0)
    v=np.sign(v)*np.floor(abs(v)*(1<<28)+.5)/(1<<28)
    return complex(2/period*np.sinc(f/clock)*np.sum(v*np.exp(-2j*np.pi*f*t)))

def check_pcm(rows):
    worst=0.
    for row in rows:
        for side in ('l','r'):
            value=row['fir_'+side];expected=(-1 if value<0 else 1)*((abs(value)+16384)>>15)
            require(-32768<=expected<=32767 and row['pcm_'+side]==expected,'exact unclipped PCM normalization')
            worst=max(worst,abs(row['pcm_'+side]/8192-value/(1<<28)))
    require(worst<=.5/8192,'PCM half-LSB bound')
    return worst

def analyze_tone(path,clock,grid,pcm,source,f,*,gain_mutation=1.,time_mutation=0.):
    rows=load(path/'pcm.csv');pcm_error=check_pcm(rows)
    require(len(rows)==4224 and [r['frame'] for r in rows]==list(range(4224)),'tone trace coverage')
    rows=rows[128:];tag=np.array([r['tag'] for r in rows],dtype=np.int64)
    t=((tag+1)*clock+FAST-1)//FAST/clock-24/pcm+time_mutation
    y=np.array([r['fir_l'] for r in rows])/(1<<28)
    measured,residual=fit(t,y,f);x=tone_input(source,f,clock)
    target=response(source,f,3,grid,pcm)*gain_mutation;ratio=measured/x/target
    db=float(20*np.log10(abs(ratio)));phase=float(np.angle(ratio,deg=True))
    require(abs(db)<.04,'whole-path tone gain tolerance')
    require(abs(phase)<.15,'whole-path tone phase tolerance')
    if source=='cms':require(all(r['fir_r']==0 and r['pcm_r']==0 for r in rows),'CMS stereo isolation')
    return dict(source=source,hz=f,frames=len(rows),measured_gain_db=float(20*np.log10(abs(measured/x))),
        nominal_gain_db=float(20*np.log10(abs(target))),gain_error_db=db,phase_error_degrees=phase,
        residual_rms_volts=residual,pcm_max_quantization_error_volts=pcm_error,pcm_exact=True,
        input_fundamental_peak_volts=abs(x),output_fundamental_peak_volts=abs(measured),
        scope='Actual integer RTL and rational clock against nominal uniform-grid transfer; static full volume, synthetic electrical sources.')

def continuous_samples(events,clock,grid,count):
    a,b,c=continuous_system('cms',3);poles,v=np.linalg.eig(a);drive=np.linalg.solve(v,b);observe=c@v
    state=np.zeros(len(b));cache={};index=0;now=0;level=events[0]['cms']/(1<<28)
    require(events[0]['cycle']==1,'initial alias source interval');samples=[]
    for k in range(count):
        end=((k+1)*clock+grid-1)//grid
        while now<end:
            edge=events[index+1]['cycle']-1 if index+1<len(events) else end+1;stop=min(end,edge);n=stop-now
            if n:
                if n not in cache:
                    decay=np.exp(poles*n/clock);cache[n]=(decay,drive*np.expm1(poles*n/clock)/poles)
                decay,g=cache[n];state=decay*state+g*level;now=stop
            if now==edge and index+1<len(events):index+=1;level=events[index]['cms']/(1<<28)
        y=observe@state;require(abs(y.imag)<1e-12,'real continuous response');samples.append(float(y.real))
    return np.array(samples)

def band_rms(y,rate):
    window=np.hanning(len(y));spectrum=np.fft.rfft((y-np.mean(y))*window);f=np.fft.rfftfreq(len(y),1/rate)
    return float(np.sqrt(2*np.sum(abs(spectrum[(f>=20)&(f<=18000)])**2)/(len(y)*np.sum(window**2))))

def analyze_alias(path,clock,grid,pcm):
    rows=load(path/'pcm.csv');pcm_error=check_pcm(rows);events=load(path/'events.csv');d=grid//pcm
    require(len(rows)==8320,'alias trace coverage')
    reference=continuous_samples(events,clock,grid,len(rows)*d);q,n=fir_coefficients(grid,pcm)
    reference=np.convolve(reference,q)[:len(reference)][d-1::d]
    y=np.array([r['fir_l'] for r in rows])/(1<<28);error=(y-reference)[128:]
    require(all(r['fir_r']==0 and r['pcm_r']==0 for r in rows),'alias right channel isolation')
    from mixer_model import transfer
    from dac_volume_model import passive
    span=44212899/(1<<28);scale=abs(transfer(0)[2]*passive(1000,3))*span
    band=band_rms(error,pcm);band_db=float(20*np.log10(band/scale))
    require(band_db< -75,'whole-path synthetic alias error band')
    f0=7159090/1024;h=25 if grid==192000 else 53;fold=abs((h*f0+pcm/2)%pcm-pcm/2)
    t=np.array([((r['tag']+1)*clock+FAST-1)//FAST/clock-24/pcm for r in rows[128:]])
    # Fit other resolved low odd harmonics to reduce finite-record leakage.
    others=sorted({abs((j*f0+pcm/2)%pcm-pcm/2) for j in range(1,128,2) if j!=h})
    line,_=fit(t,y[128:],fold,others);ref_line,_=fit(t,reference[128:],fold,others)
    return dict(frames=8192,coarse_samples=len(reference)*d,source='synthetic clock-held CMS-like square, no native SAA1099 engine',
        fundamental_hz=f0,active_span_volts=span,reference='continuous six-state CMS and common output network at every observed edge, then identical quantized FIR',
        difference_max_volts=float(np.max(abs(error))),difference_rms_volts=float(np.sqrt(np.mean(error**2))),
        difference_band_20_18000_rms_volts=band,difference_band_db_relative_midband_step=band_db,
        engineering_reference_volts=scale,reference_definition='active input span times absolute CMS DC branch gain times common-output gain at 1 kHz; not dBFS or SNR',
        fft_bin_hz=pcm/8192,window='Hann, finite 20..18000 Hz bins',selected_harmonic=h,selected_folded_hz=fold,
        selected_line_peak_volts=abs(line),continuous_reference_line_peak_volts=abs(ref_line),
        selected_line_db_relative_midband_step=float(20*np.log10(abs(line)/scale)),
        selected_excess_peak_volts=abs(line-ref_line),pcm_max_quantization_error_volts=pcm_error,
        scope='Pre-PCM Q28 line/error measurement, one synthetic high-frequency tone; excludes physical calibration and a native noise/full-voice bound.')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--probe',action='store_true');a=p.parse_args()
    out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'local output');out.mkdir(parents=True,exist_ok=False)
    sources=[ROOT/'rtl/analog'/n for n in ('sb_audio_chain.sv','sb_audio_output.sv','sb_audio_fine_sources.sv','sb_audio_fast_aperture.sv','sb_audio_frame_sum.sv','sb_audio_decimator.sv','sb_audio_normalize.sv')]
    bench=ROOT/'tests/sb_audio_response_tb.sv'
    tracked=sources+list((ROOT/'rtl/analog').glob('*.svh'))+[bench]+[ROOT/'tools'/n for n in ('qualify_audio_response.py','audio_response_model.py','audio_output_model.py','cms_prefilter_model.py','opl_prefilter_model.py','mixer_model.py','dac_linear_model.py','dac_volume_model.py','dac_switched_model.py','audio_decimator_model.py','qualify_card.py','build_cleanup.py')]
    before={f.relative_to(ROOT).as_posix():sha(f) for f in tracked};baseline=json.loads((ROOT/'docs/audio-chain-validation.json').read_text(encoding='utf-8'))
    for f in sources+[ROOT/'rtl/analog'/n for n in ('sb_audio_output_coeffs.svh','sb_dsp_event_coeffs.svh','sb_opl_prefilter_coeffs.svh','sb_cms_prefilter_coeffs.svh','sb_audio_decimator_coeffs.svh')]:
        require(before[f.relative_to(ROOT).as_posix()]==baseline['source_hashes'][f.relative_to(ROOT).as_posix()],'unchanged mapped RTL and coefficient tables')
    runtime=ROOT/'work/toolchain/ucrt64';verilator=runtime/'bin/verilator_bin.exe';make=Path('C:/msys64/ucrt64/bin/mingw32-make.exe')
    tools={str(f):sha(f) for f in (verilator,make)};env=os.environ.copy();env['PATH']='C:/msys64/ucrt64/bin;C:/msys64/usr/bin;'+env['PATH'];env['VERILATOR_ROOT']=(runtime/'share/verilator').as_posix()
    (out/'inputs.json').write_text(json.dumps(dict(source_hashes=before,tools=tools,area_evidence_reused='docs/audio-chain-validation.json',area_validation_sha256=sha(ROOT/'docs/audio-chain-validation.json')),indent=2)+'\n',encoding='utf-8')
    curves,sweep=characterize();require(sweep['impedance_state_max_complex_error']<1e-12,'cascade vs independent impedances');require(sweep['continuous_modal_transition_max_error']<1e-12,'modal event reference vs Taylor exponential');require(sweep['max_magnitude_error_db']<.02 and sweep['max_phase_error_degrees']<.1,'nominal-grid sweep tolerance')
    write_csv(out/'response.csv',curves);runs=[]
    for clock,grid,pcm in (CONFIGS[:1] if a.probe else CONFIGS):
        folder=out/f'compile-{clock}-{grid}-{pcm}';folder.mkdir();(folder/'tmp').mkdir();env.update(TEMP=str(folder/'tmp'),TMP=str(folder/'tmp'),TMPDIR=str(folder/'tmp'))
        print('COMPILE RESPONSE',clock,grid,pcm,flush=True)
        commands=(([verilator,'--cc','--exe','--main','--timing','--assert','-Wno-fatal','--top-module','sb_audio_response_tb','--Mdir','obj_dir','-I'+str(ROOT/'rtl/analog'),'-CFLAGS','-std=c++20 -D_GLIBCXX_USE_CXX11_ABI=0',f'-GCLOCK_HZ={clock}',f'-GGRID_HZ={grid}',f'-GPCM_HZ={pcm}',bench]+sources,'compile.log'),
            ([make,'-C','obj_dir','-f','Vsb_audio_response_tb.mk','-j2'],'build.log'))
        for cmd,name in commands:
            with (folder/name).open('w') as log:code=subprocess.run(list(map(str,cmd)),cwd=folder,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
            require(code==0,(folder/name).read_text()[-6000:])
        remove_compiler_cache(folder)
        cases=[(i,f,4096) for i in range(3) for f in (750,18000)]+[(3,0,8192)]
        for source,f,frames in cases:
            case=out/f'{clock}-{grid}-{pcm}-{source}-{f}';case.mkdir();print('RUN RESPONSE',case.name,flush=True)
            with (case/'simulation.log').open('w') as log:code=subprocess.run([str(folder/'obj_dir/Vsb_audio_response_tb.exe'),f'+SOURCE={source}',f'+FREQUENCY={f}',f'+FRAMES={frames}'],cwd=case,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
            require(code==0 and 'PASS RESPONSE' in (case/'simulation.log').read_text(),(case/'simulation.log').read_text()[-3000:])
            analysis=analyze_alias(case,clock,grid,pcm) if source==3 else analyze_tone(case,clock,grid,pcm,SOURCES[source],f)
            runs.append(dict(name=case.name,result='pass',clock_hz=clock,grid_hz=grid,pcm_hz=pcm,analysis=analysis,
                artifact_hashes={p.name:sha(p) for p in case.iterdir() if p.suffix in ('.csv','.log')}))
            (out/'checkpoint.json').write_text(json.dumps(dict(source_hashes=before,sweep=sweep,runs=runs),indent=2)+'\n',encoding='utf-8')
            print('PASS RESPONSE',analysis,flush=True)
    # Negative controls are deliberately wrong analysis assumptions on identified genuine RTL traces.
    negatives=[];first=out/f'{CONFIGS[0][0]}-{CONFIGS[0][1]}-{CONFIGS[0][2]}-1-750'
    for label,gain,time,expected in (('duplicated-gain',2.,0.,'whole-path tone gain tolerance'),('wrong-timestamp',1.,1/48000,'whole-path tone phase tolerance')):
        try:analyze_tone(first,*CONFIGS[0],'opl',750,gain_mutation=gain,time_mutation=time)
        except RuntimeError as exc:require(str(exc)==expected,'specific response negative rejection');negatives.append(dict(name=label,result='rejected',assertion=str(exc)))
        else:raise RuntimeError('response negative must fail')
    require(before=={f.relative_to(ROOT).as_posix():sha(f) for f in tracked},'sources unchanged during response suite')
    require(tools=={str(f):sha(f) for f in (verilator,make)},'tools unchanged during response suite')
    result=dict(result='pass',probe=a.probe,source_hashes=before,tools=tools,sweep=sweep,runs=runs,negative_controls=negatives,
        response_csv_sha256=sha(out/'response.csv'),rtl_changed=False,area_reused=True,native_engines_used=False,firmware_used=False,fitter_run=False,board_test=False)
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8');print('PASS RESPONSE SUITE',flush=True)
if __name__=='__main__':main()
