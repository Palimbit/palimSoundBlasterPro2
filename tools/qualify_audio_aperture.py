#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare clock-resolved aperture RTL to event-duration integration."""
import argparse,bisect,csv,json,math,os,subprocess
from pathlib import Path
from qualify_card import ROOT,sha,require
from build_cleanup import remove_compiler_cache

def rows(path):
    with path.open(newline='') as stream:return [{k:int(v) for k,v in r.items()} for r in csv.DictReader(stream)]

def analyze(folder,clock,rate):
    events=rows(folder/'events.csv');outputs=rows(folder/'outputs.csv');streams={};by_epoch={}
    for epoch in (0,1,2):
        data=[r for r in events if r['epoch']==epoch];require(data[0]['cycle']==1,'initial source level')
        require(all(a['cycle']<b['cycle'] for a,b in zip(data,data[1:])),'ordered events')
        starts=[r['cycle'] for r in data];integrals=[[0],[0]]
        for a,b in zip(data,data[1:]):
            for c,k in enumerate(('left','right')):integrals[c].append(integrals[c][-1]+a[k]*(b['cycle']-a['cycle']))
        streams[epoch]=(data,starts,integrals);by_epoch[epoch]=[]
    def prefix(epoch,t,c):
        if t==0:return 0
        data,starts,areas=streams[epoch];i=bisect.bisect_right(starts,t)-1
        return areas[c][i]+data[i][('left','right')[c]]*(t-starts[i]+1)
    def rounded(a,n):
        q,r=divmod(abs(a),n);return (-1 if a<0 else 1)*(q+(2*r>=n))
    max_error=0;ties=0;point_errors=[];intervals=set()
    sw=32+(((clock+rate-1)//rate)-1).bit_length()
    for r in outputs:
        epoch=r['epoch'];i=len(by_epoch[epoch]);require(r['index']==i,'sequential window indexes')
        start=(i*clock+rate-1)//rate;end=((i+1)*clock+rate-1)//rate;n=end-start;intervals.add(n)
        require(r['cycle']==end+sw and r['window_cycles']==n,'exact rational cadence and latency')
        for c,k in enumerate(('left','right')):
            area=prefix(epoch,end,c)-prefix(epoch,start,c);expected=rounded(area,n)
            require(r[k]==expected,'aperture interval reference mismatch')
            max_error=max(max_error,abs(r[k]-area/n));ties+=int(abs(area)%n*2==n)
        if epoch>0:require((r['left'],r['right'])==(0,0),'no stale area after reset or disable')
        if epoch==0 and 80<=i<310:require((r['left'],r['right'])==(1<<28,-(1<<28)),'unity signed DC')
        if epoch==0 and 1400<=i<1840:
            point=prefix(epoch,end,0)-prefix(epoch,end-1,0);point_errors.append(abs(r['left']-point)/(1<<28))
        by_epoch[epoch].append(r)
    require([len(by_epoch[e]) for e in (0,1,2)]==[3328,256,256],'complete epoch coverage')
    require(max_error<=.5 and ties>=100,'nearest rounding and half-way cases')
    require(set(intervals)=={clock//rate,(clock+rate-1)//rate},'both fractional periods exercised')
    require(min(point_errors)>.45,'fast pulse coverage differs from endpoint sampling')
    # Independent analytic continuous boxcar bound, not a calibrated card claim.
    aperture_db={str(f):20*math.log10(abs(math.sin(math.pi*f/rate)/(math.pi*f/rate))) for f in (1000,18000,20000)}
    return dict(outputs=len(outputs),source_events=len(events),interval_cycles=sorted(intervals),
        exact_integer_match=True,max_rounding_error_lsb=max_error,half_way_channel_cases=ties,
        reset_silence_outputs=512,fast_pulse_min_endpoint_difference_volts=min(point_errors),
        aperture_only_analytic_gain_db=aperture_db,divider_latency_cycles=sw)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--negative-controls',action='store_true');p.add_argument('--clocks',nargs='+',type=int,default=[50000000,28125000]);p.add_argument('--rates',nargs='+',type=int,default=[192000,384000]);a=p.parse_args()
    out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'local output');out.mkdir(parents=True,exist_ok=False)
    core=ROOT/'rtl/analog/sb_audio_aperture.sv';bench=ROOT/'tests/sb_audio_aperture_tb.sv'
    tracked=[core,bench,Path(__file__),ROOT/'tools/qualify_card.py',ROOT/'tools/build_cleanup.py']
    before={x.relative_to(ROOT).as_posix():sha(x) for x in tracked};(out/'inputs.json').write_text(json.dumps(dict(source_hashes=before),indent=2)+'\n',encoding='utf-8')
    env=os.environ.copy();env['PATH']='C:/msys64/ucrt64/bin;C:/msys64/usr/bin;'+env['PATH'];env['VERILATOR_ROOT']=(ROOT/'work/toolchain/ucrt64/share/verilator').as_posix()
    cases=[(f'{c}-{r}',c,r,None,None) for c in a.clocks for r in a.rates]
    if a.negative_controls:
        cases += [('negative-snapshot',50000000,192000,('dividend_l<=area_l[SW-1]?-area_l:area_l;',"dividend_l<=$unsigned(source_left[31]?-$signed(source_left):$signed(source_left))*(count+1'b1);\n                negative_l<=source_left[31];"),'aperture interval reference mismatch'),
            ('negative-truncation',50000000,192000,('((next_rem_l<<1)>={1\'b0,divisor})',"1'b0"),'aperture interval reference mismatch'),
            ('negative-fixed-period',50000000,192000,('phase<=phase+OUTPUT_HZ-CLOCK_HZ;',"phase<=0;"),'aperture count phase and fixed divider latency')]
    runs=[]
    for name,clock,rate,mutation,rejection in cases:
        folder=out/name;folder.mkdir();(folder/'tmp').mkdir();env.update(TEMP=str(folder/'tmp'),TMP=str(folder/'tmp'),TMPDIR=str(folder/'tmp'));selected=core
        if mutation:
            old,new=mutation;text=core.read_text(encoding='utf-8');require(text.count(old)==1,'unique mutation');selected=folder/core.name;selected.write_text(text.replace(old,new),encoding='utf-8')
        print('RUN APERTURE',name,flush=True)
        commands=[([ROOT/'work/toolchain/ucrt64/bin/verilator_bin.exe','--cc','--exe','--main','--timing','--assert','-Wno-fatal','--top-module','sb_audio_aperture_tb','--Mdir','obj_dir','-CFLAGS','-std=c++20 -D_GLIBCXX_USE_CXX11_ABI=0',f'-GCLOCK_HZ={clock}',f'-GOUTPUT_HZ={rate}',selected,bench],'compile.log'),
            (['C:/msys64/ucrt64/bin/mingw32-make.exe','-C','obj_dir','-f','Vsb_audio_aperture_tb.mk','-j2'],'build.log'),([folder/'obj_dir/Vsb_audio_aperture_tb.exe'],'simulation.log')]
        for cmd,logname in commands:
            with (folder/logname).open('w') as log:code=subprocess.run([str(v) for v in cmd],cwd=folder,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
            if name=='negative-fixed-period' and logname=='simulation.log':require(code!=0 and rejection in (folder/logname).read_text(),'specific cadence negative')
            else:require(code==0,(folder/logname).read_text()[-6000:])
            if logname=='build.log':remove_compiler_cache(folder)
        if mutation:
            if name!='negative-fixed-period':
                try:analyze(folder,clock,rate)
                except RuntimeError as exc:
                    require(str(exc)==rejection,'specific numerical rejection');(folder/'analysis.log').write_text(str(exc)+'\n',encoding='utf-8')
                else:raise RuntimeError('negative must fail')
            run=dict(name=name,result='rejected',assertion=rejection,mutant_sha256=sha(selected))
        else:
            analysis=analyze(folder,clock,rate);print('PASS APERTURE',name,analysis,flush=True);run=dict(name=name,result='pass',clock_hz=clock,output_hz=rate,analysis=analysis)
        run['artifact_hashes']={n:sha(folder/n) for n in ('events.csv','outputs.csv','simulation.log','compile.log','analysis.log') if (folder/n).exists()};runs.append(run)
        (out/'checkpoint.json').write_text(json.dumps(dict(source_hashes=before,runs=runs),indent=2)+'\n',encoding='utf-8')
    require(before=={x.relative_to(ROOT).as_posix():sha(x) for x in tracked},'sources unchanged')
    (out/'result.json').write_text(json.dumps(dict(result='pass',source_hashes=before,runs=runs,
        scope='clock-resolved held-level aperture; synthetic native-rate stimuli; no complete analog chain or native core composition',
        integrated_in_card=False,board_test=False,firmware_used=False),indent=2)+'\n',encoding='utf-8')
if __name__=='__main__':main()
