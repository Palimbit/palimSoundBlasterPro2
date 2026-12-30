// SPDX-License-Identifier: GPL-3.0-or-later
`timescale 1ns/1ps
module sb_audio_economy_tb #(parameter integer GRID_HZ=384000,PCM_HZ=48000,FS_POW=2);
    reg clk=0;always #10 clk=~clk;
    reg reset_n=0,enabled=1,mute=1;
    reg [7:0] dac_code=0;
    reg signed [31:0] opl_volts=0,cms_left_volts=0,cms_right_volts=0;
    reg [1:0] volume_setting=0;
    wire valid0,valid1,clip0,clip1,fault0,fault1,inter0,inter1;
    wire signed [15:0] left0,right0,left1,right1;
    wire [31:0] frame0,frame1,tag0,tag1;
    sb_audio_chain #(.GRID_HZ(GRID_HZ),.PCM_HZ(PCM_HZ),.FS_POW(FS_POW)) reference_path(.*,
        .valid(valid0),.pcm_clipped(clip0),.fault(fault0),.intermediate_clip(inter0),
        .pcm_left(left0),.pcm_right(right0),.pcm_frame(frame0),.pcm_source_tag(tag0));
    sb_audio_economy #(.GRID_HZ(GRID_HZ),.PCM_HZ(PCM_HZ),.FS_POW(FS_POW)) economy_path(.*,
        .valid(valid1),.pcm_clipped(clip1),.fault(fault1),.intermediate_clip(inter1),
        .pcm_left(left1),.pcm_right(right1),.pcm_frame(frame1),.pcm_source_tag(tag1));
    reg [32:0] dsp_expected[0:15],opl_expected[0:15];
    reg [64:0] cms_expected[0:15];
    integer dsp_cycle[0:15],opl_cycle[0:15],cms_cycle[0:15];
    integer dsp_produced=0,dsp_compared=0,opl_produced=0,opl_compared=0,cms_produced=0,cms_compared=0;
    integer latency_min=100000,latency_max=0,queued_cycles=0;
    always @(negedge clk)begin
        if(!reset_n || !enabled)begin
            dsp_produced=0;dsp_compared=0;opl_produced=0;opl_compared=0;cms_produced=0;cms_compared=0;
        end else begin
            if(economy_path.output_network.pending)queued_cycles++;
            if(reference_path.dsp_valid)begin
                dsp_expected[dsp_produced%16]={reference_path.dc,reference_path.dsp_value};dsp_cycle[dsp_produced%16]=cycles;dsp_produced++;
            end
            if(economy_path.dsp_valid)begin
                if(dsp_produced<=dsp_compared || economy_path.dsp_tag!=dsp_compared ||
                   {economy_path.dc,economy_path.dsp_value}!==dsp_expected[dsp_compared%16] ||
                   cycles-dsp_cycle[dsp_compared%16]!=3)$fatal(1,"DSP source sample/calendar differs");
                dsp_compared++;
            end
            if(reference_path.opl_valid)begin
                opl_expected[opl_produced%16]={reference_path.oc,reference_path.opl_value};opl_cycle[opl_produced%16]=cycles;opl_produced++;
            end
            if(economy_path.opl_valid)begin
                if(opl_produced<=opl_compared || {economy_path.oc,economy_path.opl_value}!==opl_expected[opl_compared%16] ||
                   cycles-opl_cycle[opl_compared%16]!=3)$fatal(1,"OPL source sample/calendar differs");
                opl_compared++;
            end
            if(reference_path.cms_valid)begin
                cms_expected[cms_produced%16]={reference_path.cc,reference_path.cms_l,reference_path.cms_r};cms_cycle[cms_produced%16]=cycles;cms_produced++;
            end
            if(economy_path.cms_valid)begin
                if(cms_produced<=cms_compared || {economy_path.cc,economy_path.cms_l,economy_path.cms_r}!==cms_expected[cms_compared%16] ||
                   cycles-cms_cycle[cms_compared%16]!=3)$fatal(1,"CMS source sample/calendar differs");
                cms_compared++;
            end
        end
    end
    reg [64:0] expected[0:15];
    integer reference_cycle[0:15];
    integer cycles=0;
    always @(posedge clk)cycles++;
    integer produced=0,compared=0,stereo=0,clipped_count=0,bad_sample=0,main_frames=0;
    reg [31:0] noise=32'h12345678;
    always @(negedge clk)if(reset_n && enabled)begin
        if(fault0 || fault1)$fatal(1,"audio schedule overrun ref=%b econ=%b de=%b oe=%b ce=%b sum=%b out=%b fir=%b tags=%0d/%0d/%0d slot=%0d count=%0d",fault0,fault1,economy_path.de,economy_path.oe,economy_path.ce,economy_path.sum_error,economy_path.out_error,economy_path.fir_overrun,economy_path.dsp_tag,economy_path.opl_tag,economy_path.cms_tag,economy_path.dsp.slot,economy_path.dsp.count);
        if(valid0)begin
            if(frame0!=produced)$fatal(1,"reference frame order");
            expected[frame0[3:0]]={tag0,clip0,left0,right0};produced++;
            reference_cycle[frame0[3:0]]=cycles;
        end
        if(valid1)begin
            if(frame1!=compared || produced<=compared || produced-compared>15)$fatal(1,"economy frame order");
            if(expected[frame1[3:0]]!={tag1,clip1,16'(left1+bad_sample),right1})$fatal(1,"economy PCM/tag/clip differs");
            // One pending matrix frame absorbs event/grid skew. Compare the
            // represented samples exactly; bound its additional processing delay.
            if(cycles-reference_cycle[frame1[3:0]]<48*(GRID_HZ/PCM_HZ)+18 ||
               cycles-reference_cycle[frame1[3:0]]>48*(GRID_HZ/PCM_HZ)+44)$fatal(1,"economy latency bound");

            if(cycles-reference_cycle[frame1[3:0]]<latency_min)latency_min=cycles-reference_cycle[frame1[3:0]];
            if(cycles-reference_cycle[frame1[3:0]]>latency_max)latency_max=cycles-reference_cycle[frame1[3:0]];
            if(left1!=right1)stereo++;
            if(clip1)clipped_count++;
            compared++;
        end
    end
    initial begin
        if($value$plusargs("BAD_SAMPLE=%d",bad_sample))begin end
        repeat(5)@(negedge clk);reset_n=1;
        for(integer cycle=0;cycle<1500000;cycle++)begin
            @(negedge clk);
            noise={noise[30:0],noise[31]^noise[21]^noise[1]^noise[0]};
            // Different channels, impulses, steps, asynchronous volume/mute,
            // high-frequency PRBS and sustained overload, followed by recovery.
            if(cycle%131==0)dac_code=noise[7:0];
            if(cycle%319==0)mute=~mute;
            if(cycle%40003==0)volume_setting=volume_setting+1'b1;
            case(cycle/250000)
                0:begin opl_volts=0;cms_left_volts=0;cms_right_volts=0;end
                1:begin opl_volts=32'sd134217728;cms_left_volts=-32'sd67108864;cms_right_volts=32'sd33554432;end
                2:begin opl_volts=$signed(noise)>>>3;cms_left_volts=$signed({noise[15:0],noise[31:16]})>>>4;cms_right_volts=-cms_left_volts;end
                3:begin opl_volts=32'sh7fffffff;cms_left_volts=32'sh7fffffff;cms_right_volts=32'sh80000000;volume_setting=3;mute=0;end
                4:begin opl_volts=cycle%997==0?32'sh40000000:0;cms_left_volts=cycle%503==0?-32'sh40000000:0;cms_right_volts=cycle%719==0?32'sh40000000:0;end
                5:begin opl_volts=0;cms_left_volts=0;cms_right_volts=0;dac_code=0;mute=1;end
            endcase
        end
        if(compared<1000 || stereo<100 || (FS_POW==0 && clipped_count==0))$fatal(1,"missing coverage frames=%0d stereo=%0d clips=%0d",compared,stereo,clipped_count);
        if(inter0!=inter1)$fatal(1,"intermediate clipping differs");
        // Disable clears all filter/history validity state; restart must match.
        main_frames=compared;enabled=0;repeat(5)@(negedge clk);produced=0;compared=0;enabled=1;
        repeat(150000)@(negedge clk);
        if(compared<100)$fatal(1,"restart coverage");
        $display("PASS ECONOMY grid=%0d pcm=%0d fs_pow=%0d main_frames=%0d restart_frames=%0d stereo=%0d clipped=%0d bit_exact=1",GRID_HZ,PCM_HZ,FS_POW,main_frames,compared,stereo,clipped_count);
        if(queued_cycles==0 || dsp_compared<4000 || opl_compared<4000 || cms_compared<4000)$fatal(1,"missing source/queue coverage");
        $display("PASS PIPELINE sources=%0d/%0d/%0d source_delay=3 pcm_latency=%0d..%0d queued_cycles=%0d",dsp_compared,opl_compared,cms_compared,latency_min,latency_max,queued_cycles);
        $finish;
    end
endmodule
