#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Check implicit microphone equations against the exact T2-open linear path."""
import argparse,json,math
from pathlib import Path
from mic_model import Agc,Linear,BIAS
from qualify_card import ROOT,require,sha

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'local output');out.mkdir(parents=True,exist_ok=False)
    tracked=[Path(__file__),ROOT/'tools/mic_model.py',ROOT/'tools/audio_output_model.py',ROOT/'tools/dac_switched_model.py']
    before={p.relative_to(ROOT).as_posix():sha(p) for p in tracked};runs=[]
    for rate in (192000,384000,768000):
        nonlinear=Agc(rate,isat=0.);linear=Linear(rate);worst=0.
        for i in range(rate//50):
            k=i*48000//rate;u=.003*math.sin(2*math.pi*1000*k/48000)+.001*math.sin(2*math.pi*4000*k/48000)
            y=nonlinear.tick(u);expected=BIAS+linear.tick(u,1);worst=max(worst,abs(y-expected))
        runs.append(dict(rate_hz=rate,max_difference_volts=worst));print(runs[-1],flush=True)
    require(runs[2]['max_difference_volts']<runs[1]['max_difference_volts']<runs[0]['max_difference_volts'] and runs[2]['max_difference_volts']<.002,'T2-open implicit refinement')
    require(before=={p.relative_to(ROOT).as_posix():sha(p) for p in tracked},'open-transistor sources unchanged')
    (out/'result.json').write_text(json.dumps(dict(result='pass',source_hashes=before,runs=runs,scope='Numerical equation check with IS=0. Does not calibrate the conducting transistor or certify AGC.'),indent=2)+'\n',encoding='utf-8')
if __name__=='__main__':main()
