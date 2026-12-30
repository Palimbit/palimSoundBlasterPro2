#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only evidence of source units; distinguish assumptions from calibration."""
import argparse,csv,json,re
from pathlib import Path
from qualify_card import ROOT,sha,require
from mixer_reference import verify_reference
from switched_reference import pcb_pins
from opl_context import inspect_context
from local_paths import resolve

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);a=parser.parse_args()
    out=a.output.resolve();require(out.is_relative_to(ROOT/'build'),'local output');out.mkdir(parents=True,exist_ok=False)
    tracked=[Path(__file__)]+[ROOT/n for n in ('tools/mixer_reference.py','tools/mixer_model.py','tools/dac_topology.py','tools/switched_reference.py','tools/dac_switched_model.py','tools/dac_linear_model.py','tools/qualify_card.py','tools/opl_context.py','rtl/card/sb_cms_pair.sv','docs/cms-dependency.json')]
    before={p.relative_to(ROOT).as_posix():sha(p) for p in tracked};(out/'inputs.json').write_text(json.dumps(dict(source_hashes=before),indent=2)+'\n',encoding='utf-8')
    reference=verify_reference();pins=pcb_pins();groups=[['U14.6','R34.2'],['U15.6','R40.2'],['R34.1','R40.1','R32.2','R33.2','R38.2'],
        ['U10.8','U11.1','U11.2'],['U10.7','U11.3','C55.1'],['U10.2','U11.12']]
    for group in groups:require(len({pins[k] for k in group})==1,'source-scale PCB net '+str(group))
    text=(ROOT/'reference/snark-barker/SnarkBarker.sch').read_text(encoding='utf-8')
    parts={}
    for block in text.split('$Comp\n')[1:]:
        ref=re.search(r'^F 0 "([^"]+)"',block,re.M);value=re.search(r'^F 1 "([^"]+)"',block,re.M)
        if ref and value:parts[ref[1]]=value[1]
    with (ROOT/'reference/snark-barker/SnarkBarker.csv').open(encoding='utf-8',newline='') as stream:
        bom={ref:row['Value'] for row in csv.DictReader(stream) for ref in row['Reference(s)'].split(', ')}
    for ref,value in {'R34':'10K','R40':'10K','R32':'1.5K','R33':'1.5K','C55':'10uF 16V','U10':'YM3014B'}.items():require(parts[ref]==value and bom[ref]==value,'source-scale component '+ref)
    cms=ROOT/'reference/saa1099/saa1099.sv';dep=json.loads((ROOT/'docs/cms-dependency.json').read_text(encoding='utf-8'));require(sha(cms)==dep['files']['saa1099.sv'],'pinned CMS intact')
    body=cms.read_text(encoding='utf-8');wrapper=(ROOT/'rtl/card/sb_cms_pair.sv').read_text(encoding='utf-8')
    require("18'd91 * ({1'b0,in0} + {1'b0,in1})" in body and 'o[17:10]' in body,'CMS public output integer scale')
    require("5'b00000" in body and "left0,6'b0" in wrapper and "right0,6'b0" in wrapper,'CMS amplitude and wrapper scales')
    # Own arithmetic observation, not a copy of a third-party lookup table.
    single=(15*32*91)//1024;six=(6*15*32*91)//1024
    require((single,six)==(42,255),'CMS public peak arithmetic')
    _,context=inspect_context()
    stage=resolve(context['existing_stage'])/'opl2';pkg=(stage/'opl2_pkg.sv').read_text(encoding='utf-8');dac=(stage/'dac_prep.sv').read_text(encoding='utf-8');channels=(stage/'channels.sv').read_text(encoding='utf-8')
    require('DAC_OUTPUT_WIDTH = 16;' in pkg and 'SAMPLE_WIDTH = 16;' in pkg and 'OP_OUT_WIDTH = 13;' in pkg,'OPL widths')
    require('sample_opl2_p1 <= channel <<< DAC_LEFT_SHIFT;' in dac and 'signals.channel_out*2' in channels,'OPL accumulation and output scale')
    source=ROOT/'work/level-research/ym3014b-yamaha-1994.pdf';saa=ROOT/'work/cms-research/saa1099-philips.pdf'
    require(sha(source)=='9817e2ee9b02e7dddeb085abbae08408673ca4f50e048bad44000aeafcaca76b','Yamaha local primary document')
    require(sha(saa)=='f235b939f72cb4eb3b8547fe27cdde51c17acfb41a84b55e29be3f7439f24c2e','Mullard local primary document')
    require(before=={p.relative_to(ROOT).as_posix():sha(p) for p in tracked},'sources unchanged')
    result=dict(result='documented; absolute source calibration remains open',source_hashes=before,reference=reference,additional_pcb_groups=len(groups),
        cms=dict(native_peak_one_voice=single,native_peak_six_voices=six,wrapper_shift_bits=6,native_output_signed=False,
            equivalent_input='-1500 ohm * summed sink current',reference_resistors_ohms=10000,
            datasheet_resistor_test=dict(reference_resistor_ohms=10000,load_ohms=820,one_voice_current_microamps=[155,270]),
            card_load_ohms=1500,card_two_outputs_share_load=True,
            limitation='datasheet test current range is not a calibrated bound for the two-chip card topology',source_sha256=sha(cms)),
        opl=dict(context=context,pcm_width=16,operator_width=13,channel_accumulator_factor=2,dac_prep_left_shift=0,
            external_volume_for_reference=0,serial_dac_format='10-bit mantissa and 3-bit exponent; native PCM does not expose serial codes',
            nominal_dac_swing_at_5v_text_volts=1.25,
            limitation='equating full-range PCM16 with the stated DAC swing is an unverified scaling hypothesis, not calibration'),
        primary_sources=[dict(author='Yamaha',url='https://www.bitsavers.org/components/yamaha/YM3014B_199403.pdf',sha256=sha(source),pages='2-3',distributed=False),
            dict(author='Philips/Mullard',url='https://sam.speccy.cz/systech/saa-1099_data_sheet.pdf',sha256=sha(saa),pages='3,7-8',distributed=False)],
        normalizer_policy='4V default is an engineering PCM reference; 1/2/4/8V selectable, not measured board calibration',
        next_evidence='Known-register tones and captured serial DAC/analog levels under a declared supply and load; measure both CMS alone and together',
        changed_external_sources=False,board_test=False,firmware_used=False)
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8');print('PASS read-only source-unit audit; no claim of calibrated physical amplitudes')
if __name__=='__main__':main()
