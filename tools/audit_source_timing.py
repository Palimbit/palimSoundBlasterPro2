#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only, source-identified timing audit of the existing native outputs."""
import argparse,json
from pathlib import Path
from qualify_card import ROOT,sha,require
from opl_context import inspect_context

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'local output');out.mkdir(parents=True,exist_ok=False)
    owned=[Path(__file__)]+[ROOT/n for n in ('rtl/card/sb_cms_pair.sv','rtl/opl/sb_card_opl_system.sv','tools/opl_context.py','tools/qualify_card.py','docs/cms-dependency.json')]
    before={f.relative_to(ROOT).as_posix():sha(f) for f in owned}
    sources,context=inspect_context()
    core=ROOT/'reference/saa1099/saa1099.sv';dependency=json.loads((ROOT/'docs/cms-dependency.json').read_text(encoding='utf-8'))
    require(sha(core)==dependency['files']['saa1099.sv'],'unmodified pinned CMS')
    initial=dict(source_hashes=before,opl_context=context,cms_sha256=sha(core));(out/'inputs.json').write_text(json.dumps(initial,indent=2)+'\n',encoding='utf-8')
    body=core.read_text(encoding='utf-8');wrapper=(ROOT/'rtl/card/sb_cms_pair.sv').read_text(encoding='utf-8')
    opl=next(f for f in sources if f.name=='cpu_pcs86_adlib_byte.sv').read_text(encoding='utf-8')
    require('ced <= ce;' in body and "if(ced) out <= ~en ? 8'h00 : o[17:10];" in body,'CMS registered output after delayed enable')
    require('CMS_CLOCK_HZ=7159090' in wrapper and 'phase+CMS_CLOCK_HZ-CLOCK_HZ' in wrapper,'CMS rational clock')
    require("64'd72*CLOCK_HZ" in opl and 'sample_phase+3579545-SAMPLE_MOD' in opl,'OPL exact rational mean source rate')
    require('else if(sample_ready)held_sample<=sample;' in opl and 'pcm_valid=active && sample_ready' in opl,'OPL held sample and same-edge registration')
    require(before=={f.relative_to(ROOT).as_posix():sha(f) for f in owned} and sha(core)==initial['cms_sha256'],'sources unchanged')
    initial.update(result='pass',cms=dict(enable_hz=7159090,output_registration='one system edge after ce; output observed by a synchronous consumer on the following edge',
        source='public held output, not six independent analog channel currents',limitation='audit of code; no physical DAC transition timing measurement'),
        opl=dict(mean_sample_rate_numerator=3579545,mean_sample_rate_denominator=72,held_pcm=True,
        observation='consume held level directly each system edge; pcm_valid is not an aperture gate',
        limitation='code-level native sample timing, not a model of the Yamaha serial DAC'),
        policy='average every held level over clock intervals; do not gate CMS with the OPL sample pulse',
        changed_external_sources=False,board_test=False)
    (out/'result.json').write_text(json.dumps(initial,indent=2)+'\n',encoding='utf-8');print('PASS native timing audit; pinned OPL/CMS read-only, no physical timing claim')
if __name__=='__main__':main()
