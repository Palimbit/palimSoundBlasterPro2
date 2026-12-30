#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Derive fast-only variants of authored branches; retain the measured originals."""
from qualify_card import ROOT,sha,require
import json
import re

def pipeline(stem,s):
    """Retain the original job/input grid, pipeline only matrix arithmetic."""
    if stem=='sb_cms_prefilter':
        start=s.index('    wire signed [63:0] product_l=')
        end=s.index('    always @(posedge clk)begin',start)
        s=s[:start]+'''    wire mac_valid,mac_valid_r,mac_overflow,mac_overflow_r;
    wire [1:0] mac_row,mac_row_r;
    wire signed [31:0] mac_left,mac_right;
    wire issue=busy && slot<10;
    wire first=slot==0 || slot==3 || slot==6,last=slot==2 || slot==5 || slot==9;
    sb_audio_mac_pipeline matrix_l(.clk(clk),.reset_n(reset_n),.enabled(enabled),
        .issue(issue),.first(first),.last(last),.tag(row),.operand(operand_l),.coefficient(coeff),
        .valid(mac_valid),.overflow(mac_overflow),.result_tag(mac_row),.result(mac_left));
    sb_audio_mac_pipeline matrix_r(.clk(clk),.reset_n(reset_n),.enabled(enabled),
        .issue(issue),.first(first),.last(last),.tag(row),.operand(operand_r),.coefficient(coeff),
        .valid(mac_valid_r),.overflow(mac_overflow_r),.result_tag(mac_row_r),.result(mac_right));
'''+s[end:]
        s=s.replace('    reg signed [67:0] accumulator_l,accumulator_r;\n','')
        s=s.replace('            accumulator_l<=0;accumulator_r<=0;','            ')
        s=s.replace('slot<=0;row<=0;accumulator_l<=0;accumulator_r<=0;job_clipped<=0;', 'slot<=0;row<=0;job_clipped<=0;')
        s=s.replace('                if(slot==10)begin','                if(slot==10 && mac_valid && mac_row==2)begin')
        s=s.replace("                end else begin\n                    slot<=slot+1'b1;", "                end else if(slot<10)begin\n                    slot<=slot+1'b1;")
        s=s.replace('state_l[i]<=next_l[i];state_r[i]<=next_r[i];','state_l[i]<=i==2?mac_left:next_l[i];state_r[i]<=i==2?mac_right:next_r[i];')
        s=s.replace('left<=next_l[2];right<=next_r[2];','left<=mac_left;right<=mac_right;')
        s=s.replace('group_clipped || job_clipped','group_clipped || job_clipped || mac_overflow || mac_overflow_r')
        start=s.index('                        next_l[row]<=limit(')
        end=s.index('\n                end',start)
        s=s[:start]+'''                        row<=row+1'b1;
                    end'''+s[end:]
        s=s.replace('            end else if(busy)begin','''            end else if(busy)begin''')
        site='            if(fast_valid && busy)overrun<=1;'
        s=s.replace(site,'''            if(mac_valid)begin
                next_l[mac_row]<=mac_left;next_r[mac_row]<=mac_right;
                job_clipped<=job_clipped || mac_overflow || mac_overflow_r;
            end
'''+site)
        return s
    # Mono source filters use the same full-width datapath and schedule.
    dsp=stem=='sb_dsp_event_filter'
    start=s.index('    wire signed [63:0] product=')
    end=s.index('    wire [39:0] scaled=' if dsp else '    always @(posedge clk)begin',start)
    last_slot=10 if dsp else 5
    first='slot==0 || slot==3 || slot==6' if dsp else 'slot==0 || slot==2'
    last='slot==2 || slot==5 || slot==9' if dsp else 'slot==1 || slot==4'
    coeff='coefficient(held_mute,duration,slot)' if dsp else 'coefficient(slot,long_period)'
    tag='row' if dsp else "{1'b0,row}"
    s=s[:start]+f'''    wire mac_valid,mac_overflow;
    wire [1:0] mac_row;
    wire signed [31:0] mac_value;
    sb_audio_mac_pipeline matrix(.clk(clk),.reset_n(reset_n),.enabled(enabled),
        .issue(busy && slot<{last_slot}),.first({first}),.last({last}),
        .tag({tag}),.operand(operand),.coefficient({coeff}),
        .valid(mac_valid),.overflow(mac_overflow),.result_tag(mac_row),.result(mac_value));
'''+s[end:]
    s=s.replace('reg signed [67:0] accumulator;','')
    s=s.replace('accumulator<=0;','')
    s=s.replace(f'                if(slot=={last_slot})begin',f'                if(slot=={last_slot} && mac_valid && mac_row=={2 if dsp else 1})begin')
    s=s.replace("                end else begin\n                    slot<=slot+1'b1;",f"                end else if(slot<{last_slot})begin\n                    slot<=slot+1'b1;")
    s=s.replace('state[i]<=next_state[i];',f'state[i]<=i=={2 if dsp else 1}?mac_value:next_state[i];')
    s=s.replace('mixed_volts<=next_state[2];','mixed_volts<=mac_value;')
    s=s.replace('pending_volts<=next_state[1];','pending_volts<=mac_value;')
    s=s.replace('group_clipped || job_clipped','group_clipped || job_clipped || mac_overflow')
    start=s.index('                        next_state[row]<=limited;')
    end=s.index('\n                end',start)
    s=s[:start]+('                        row<=row+1\'b1;' if dsp else '                        row<=1;')+'''
                    end'''+s[end:]
    site='            if(busy)begin' if dsp else '            if(fast_valid && busy)overrun<=1;'
    s=s.replace(site,'''            if(mac_valid)begin
                next_state[mac_row]<=mac_value;job_clipped<=job_clipped || mac_overflow;
            end
'''+site)
    if dsp:
        # A DAC event can coincide with a grid boundary. Two terms per clock
        # leave room for both jobs without delaying a represented publication.
        s=s.replace('    sb_audio_mac_pipeline matrix(','''    wire [3:0] extra_slot=slot+1'b1;
    wire [1:0] extra_selected=source_index(extra_slot);
    wire signed [31:0] extra_operand=extra_selected==3?held:state[extra_selected];
    wire signed [31:0] extra_coefficient=(slot==2 || slot==5)?32'sd0:coefficient(held_mute,duration,extra_slot);
    sb_audio_mac_pipeline #(.LANES(2)) matrix(''')
        s=s.replace('.last(slot==2 || slot==5 || slot==9)', '.last(slot==2 || slot==5 || slot==8)')
        s=s.replace('.tag(row),.operand(operand),', '.operand_extra(extra_operand),.coefficient_extra(extra_coefficient),\n        .tag(row),.operand(operand),')
        s=s.replace("slot<=slot+1'b1;", "slot<=slot==0?2:slot==2?3:slot==3?5:slot==5?6:slot==6?8:10;")
        s=s.replace('if(slot==2 || slot==5 || slot==9)', 'if(slot==2 || slot==5 || slot==8)')
        # Six issued pairs plus the pipeline retire in the same eleven clocks
        # as the original ten-term job. Keep that job/queue calendar exact;
        # delay publication separately to match the OPL/CMS pipeline by 3 clocks.
        s=s.replace('if(slot==10 && mac_valid && mac_row==2)begin','if(slot==11)begin')
        s=s.replace('state[i]<=i==2?mac_value:next_state[i];','state[i]<=next_state[i];')
        s=s.replace('mixed_volts<=mac_value;','mixed_volts<=next_state[2];')
        s=s.replace('group_clipped || job_clipped || mac_overflow','group_clipped || job_clipped')
        s=s.replace('end else if(slot<10)begin', '''end else if(slot==10)begin
                    if(mac_valid && mac_row==2)slot<=11;
                end else if(slot<10)begin''')
        for signal in ('valid','mixed_volts','frame_tag','clipped'):
            s=re.sub(r'\b'+signal+r'<=','raw_'+signal+'<=',s)
        declaration='''    reg raw_valid,raw_clipped;
    reg signed [31:0] raw_mixed_volts;
    reg [31:0] raw_frame_tag;
    reg [1:0] publication_valid;
    reg signed [31:0] publication_value[0:1];
    reg [31:0] publication_tag[0:1];
    reg [1:0] publication_clip;
    always @(posedge clk)begin
        valid<=0;
        if(!reset_n || !enabled)begin
            publication_valid<=0;publication_clip<=0;mixed_volts<=0;frame_tag<=0;clipped<=0;
            for(integer i=0;i<2;i++)begin publication_value[i]<=0;publication_tag[i]<=0;end
        end else begin
            publication_valid<={publication_valid[0],raw_valid};
            if(raw_valid)begin publication_value[0]<=raw_mixed_volts;publication_tag[0]<=raw_frame_tag;publication_clip[0]<=raw_clipped;end
            if(publication_valid[0])begin publication_value[1]<=publication_value[0];publication_tag[1]<=publication_tag[0];publication_clip[1]<=publication_clip[0];end
            if(publication_valid[1])begin mixed_volts<=publication_value[1];frame_tag<=publication_tag[1];clipped<=publication_clip[1];valid<=1;end
        end
    end
'''
        # Insert after the module port list, before the first localparam.
        s=s.replace('    localparam integer FAST_HZ=',declaration+'    localparam integer FAST_HZ=',1)
    return s

def emit(pipelined=False):
    pin=json.loads((ROOT/'docs/native-dsp-audio-validation.json').read_text(encoding='utf-8'))['source_hashes']
    text=['// SPDX-License-Identifier: GPL-3.0-or-later','// Generated by tools/prepare_audio_fine.py from identified authored branches.',
          ('// Same 1.536 MHz represented grid and matrices; registered MAC pipeline.' if pipelined
           else '// Publish every 1.536 MHz boundary; coefficient tables and MACs unchanged.')]
    for stem in ('sb_opl_prefilter','sb_cms_prefilter','sb_dsp_event_filter'):
        path=ROOT/f'rtl/analog/{stem}.sv';require(sha(path)==pin[path.relative_to(ROOT).as_posix()],'measured original '+stem)
        s=path.read_text(encoding='utf-8').replace('module '+stem+' #','module '+stem+('_pipelined' if pipelined else '_fine')+' #').replace('OUTPUT_HZ=384000','OUTPUT_HZ=1536000')
        s=s.replace('OUTPUT_HZ!=192000 && OUTPUT_HZ!=384000','OUTPUT_HZ!=1536000').replace('[$clog2(RATIO)-1:0]','[0:0]')
        text.append('\n'.join(line.rstrip() for line in pipeline(stem,s).splitlines())+'\n' if pipelined else s)
    return '\n'.join(text)

if __name__=='__main__':
    (ROOT/'rtl/analog/sb_audio_fine_sources.sv').write_text(emit(),encoding='utf-8')
    (ROOT/'rtl/analog/sb_audio_pipelined_sources.sv').write_text(emit(True),encoding='utf-8')
    print('Generated authored fine-grid and pipelined variants; originals unchanged')
