// SPDX-License-Identifier: GPL-3.0-or-later
// Exact-arithmetic economical schedule: shared stereo FIR and output MACs.
// Same source filters, matrices, rounding, state widths and sample timestamps.
module sb_audio_economy #(parameter integer CLOCK_HZ=50000000,GRID_HZ=384000,PCM_HZ=48000,FS_POW=2)(
    input wire clk,reset_n,enabled,input wire [7:0] dac_code,input wire mute,
    input wire signed [31:0] opl_volts,cms_left_volts,cms_right_volts,input wire [1:0] volume_setting,
    output wire valid,pcm_clipped,output reg fault,intermediate_clip,
    output wire signed [15:0] pcm_left,pcm_right,output reg [31:0] pcm_frame,pcm_source_tag
);
    initial if(CLOCK_HZ!=50000000)$error("economy schedule qualified only at 50 MHz");
    localparam integer FINE_RATIO=1536000/GRID_HZ,D=GRID_HZ/PCM_HZ;
    initial begin
        if(GRID_HZ!=192000 && GRID_HZ!=384000)$error("supported coarse grid");
        if(PCM_HZ!=48000 && PCM_HZ!=96000)$error("supported PCM rate");
    end
    wire signed [31:0] dsp_value,opl_value,cms_l,cms_r;
    wire dsp_valid,opl_valid,cms_valid,de,oe,ce,dc,oc,cc;wire [31:0] dsp_tag;
    reg [31:0] opl_tag,cms_tag;
    // Source matrix publication is three clocks later than the reference. Keep
    // a live volume change attached to the same represented input timestamp.
    reg [1:0] volume_delay[0:2];
    always @(posedge clk)begin
        if(!reset_n || !enabled)begin
            for(integer i=0;i<3;i++)volume_delay[i]<=0;
        end else begin
            volume_delay[0]<=volume_setting;
            for(integer i=1;i<3;i++)volume_delay[i]<=volume_delay[i-1];
        end
    end
    sb_dsp_event_filter_pipelined #(.CLOCK_HZ(CLOCK_HZ)) dsp(.clk(clk),.reset_n(reset_n),.enabled(enabled),.dac_code(dac_code),.mute(mute),.mixed_volts(dsp_value),.frame_tag(dsp_tag),.valid(dsp_valid),.overrun(de),.clipped(dc));
    sb_opl_prefilter_pipelined #(.CLOCK_HZ(CLOCK_HZ)) opl(.clk(clk),.reset_n(reset_n),.enabled(enabled),.source_volts(opl_volts),.mixed_volts(opl_value),.valid(opl_valid),.overrun(oe),.clipped(oc));
    sb_cms_prefilter_pipelined #(.CLOCK_HZ(CLOCK_HZ)) cms(.clk(clk),.reset_n(reset_n),.enabled(enabled),.source_left(cms_left_volts),.source_right(cms_right_volts),.left(cms_l),.right(cms_r),.valid(cms_valid),.overrun(ce),.clipped(cc));
    wire dr,orr,crr,sum_valid,sum_error,sum_clipped;wire [31:0] sum_tag;wire signed [31:0] sum_l,sum_r;
    sb_audio_frame_sum join_frames(.clk(clk),.reset_n(reset_n),.enabled(enabled),.dsp_valid(dsp_valid),.opl_valid(opl_valid),.cms_valid(cms_valid),
        .dsp_tag(dsp_tag),.opl_tag(opl_tag),.cms_tag(cms_tag),.dsp_left(dsp_value),.dsp_right(dsp_value),.opl_left(opl_value),.opl_right(opl_value),
        .cms_left(cms_l),.cms_right(cms_r),.dsp_ready(dr),.opl_ready(orr),.cms_ready(crr),.valid(sum_valid),.protocol_error(sum_error),.clipped(sum_clipped),.frame_tag(sum_tag),.left(sum_l),.right(sum_r));
    wire out_ready,out_valid,out_error,out_clipped;wire signed [31:0] out_l,out_r;wire [31:0] out_tag;
    sb_audio_output_serial #(.CLOCK_HZ(CLOCK_HZ)) output_network(.clk(clk),.reset_n(reset_n),.enabled(enabled),.sample_enable(sum_valid),.source_tag(sum_tag),
        .source_left(sum_l),.source_right(sum_r),.volume_setting(volume_delay[2]),.ready(out_ready),.valid(out_valid),.overrun(out_error),.clipped(out_clipped),.frame_tag(out_tag),.left(out_l),.right(out_r));
    reg [$clog2(FINE_RATIO)-1:0] coarse_phase;reg [$clog2(D)-1:0] export_phase;
    wire coarse_valid=out_valid && coarse_phase==FINE_RATIO-1;
    wire fir_ready,fir_valid,fir_overrun,fir_clipped;wire signed [31:0] fir_l,fir_r;
    reg [31:0] export_end_tag,next_pcm_frame;
    sb_audio_decimator_serial #(.DECIMATION(D)) fir(.clk(clk),.reset_n(reset_n),.enabled(enabled),.sample_enable(coarse_valid),.left_volts(out_l),.right_volts(out_r),
        .ready(fir_ready),.valid(fir_valid),.overrun(fir_overrun),.clip_left(),.clip_right(),.clipped(fir_clipped),.left(fir_l),.right(fir_r));
    sb_audio_normalize #(.FS_POW(FS_POW)) normalize(.clk(clk),.reset_n(reset_n),.enabled(enabled),.sample_enable(fir_valid),.left_volts(fir_l),.right_volts(fir_r),
        .ready(),.valid(valid),.clip_left(),.clip_right(),.clipped(pcm_clipped),.left(pcm_left),.right(pcm_right));
    always @(posedge clk)begin
        if(!reset_n || !enabled)begin
            opl_tag<=0;cms_tag<=0;coarse_phase<=0;export_phase<=0;export_end_tag<=0;next_pcm_frame<=0;pcm_frame<=0;pcm_source_tag<=0;fault<=0;intermediate_clip<=0;
        end else begin
            if(opl_valid)opl_tag<=opl_tag+1'b1;if(cms_valid)cms_tag<=cms_tag+1'b1;
            if(out_valid)coarse_phase<=coarse_phase==FINE_RATIO-1?0:coarse_phase+1'b1;
            if(coarse_valid)begin
                export_phase<=export_phase==D-1?0:export_phase+1'b1;
                if(export_phase==D-1)export_end_tag<=out_tag;
            end
            if(fir_valid)begin pcm_frame<=next_pcm_frame;next_pcm_frame<=next_pcm_frame+1'b1;pcm_source_tag<=export_end_tag;end
            if(de || oe || ce || sum_error || out_error || fir_overrun || (sum_valid && !out_ready) || (coarse_valid && !fir_ready))fault<=1;
            if(dc || oc || cc || sum_clipped || out_clipped || fir_clipped)intermediate_clip<=1;
        end
    end
endmodule
