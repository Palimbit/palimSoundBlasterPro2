// SPDX-License-Identifier: GPL-3.0-or-later
`timescale 1ns/1ps
module sb_audio_chain_contract_tb;
    parameter integer CLOCK_HZ=50000000;
    reg clk=0;always #10 clk=~clk;
    reg reset_n=0,enabled=0,mute=0;reg [7:0] dac_code=255;
    reg signed [31:0] opl_volts=32'sd1879048192;
    wire valid,pcm_clipped,fault,intermediate_clip;wire signed [15:0] pcm_left,pcm_right;wire [31:0] pcm_frame,pcm_source_tag;
    sb_audio_chain #(.CLOCK_HZ(CLOCK_HZ),.FS_POW(0)) dut(.clk(clk),.reset_n(reset_n),.enabled(enabled),.dac_code(dac_code),.mute(mute),
        .opl_volts(opl_volts),.cms_left_volts(32'sd0),.cms_right_volts(32'sd0),.volume_setting(2'd3),.*);
    reg manual_enable=0,manual_sample=0;reg [31:0] manual_tag=0;wire manual_error,manual_valid;
    sb_audio_output #(.CLOCK_HZ(CLOCK_HZ)) manual(.clk(clk),.reset_n(reset_n),.enabled(manual_enable),.sample_enable(manual_sample),.source_tag(manual_tag),
        .source_left(32'sd0),.source_right(32'sd0),.volume_setting(2'd3),.ready(),.valid(manual_valid),.overrun(manual_error),.clipped(),.frame_tag(),.left(),.right());
    integer frames=0,negative_clips=0,positive_clips=0;reg zero_epoch=0;
    function automatic integer convert(input integer value);
        longint x;begin x=value;x=x<0?-(((-x)+4096)>>>13):(x+4096)>>>13;return x>32767?32767:x< -32768?-32768:int'(x);end
    endfunction
    always @(posedge clk)begin
        #1;
        if(enabled && reset_n)begin
            if(fault || intermediate_clip)$fatal(1,"chain contract capacity and intermediate range");
            if(valid)begin
                if(pcm_frame!=frames || pcm_source_tag!=(frames+1)*32-1)$fatal(1,"chain contract output tags");
                if(pcm_left!=pcm_right || pcm_left!=convert(dut.fir_l))$fatal(1,"chain contract PCM arithmetic");
                if(pcm_clipped!=(dut.fir_l>32'sd268431359 || dut.fir_l< -32'sd268439551))$fatal(1,"chain contract PCM clip flag");
                if(pcm_left== -32768 && pcm_clipped)negative_clips++;
                if(pcm_left==32767 && pcm_clipped)positive_clips++;
                if(zero_epoch && (pcm_left!=0 || pcm_clipped))$fatal(1,"old FIR history masked after epoch reset frame=%0d pcm=%0d fir=%0d sum=%0d out=%0d count=%0d job=%0d",frames,$signed(pcm_left),$signed(dut.fir_l),$signed(dut.sum_l),$signed(dut.out_l),dut.fir.valid_count,dut.fir.job_count);
                frames++;
            end
        end
    end
    task automatic step(input integer n);repeat(n)begin @(posedge clk);#2;end endtask
    initial begin
        step(4);@(negedge clk);reset_n=1;enabled=1;
        while(frames<128)step(1);
        @(negedge clk);opl_volts=-32'sd1879048192;dac_code=0;
        while(frames<256)step(1);
        if(negative_clips==0 || positive_clips==0)$fatal(1,"both PCM saturation polarities exercised");
        while(!(dut.output_network.busy && dut.fir.busy))step(1);
        @(negedge clk);enabled=0;step(3);
        if(valid || fault || intermediate_clip || pcm_left!=0 || pcm_right!=0 || pcm_frame!=0)$fatal(1,"whole-chain pending disable clears output");
        @(negedge clk);reset_n=0;step(3);frames=0;zero_epoch=1;opl_volts=0;dac_code=0;mute=1;
        @(negedge clk);reset_n=1;enabled=1;while(frames<64)step(1);
        @(negedge clk);enabled=0;manual_enable=1;manual_tag=7;manual_sample=1;step(1);@(negedge clk);manual_sample=0;step(2);
        if(!manual_error)$fatal(1,"output block rejects wrong first tag");
        @(negedge clk);manual_enable=0;step(2);if(manual_error || manual_valid)$fatal(1,"manual output epoch clear");
        @(negedge clk);manual_enable=1;manual_tag=0;manual_sample=1;step(1);@(negedge clk);manual_tag=1;step(1);@(negedge clk);manual_sample=0;step(2);
        if(!manual_error)$fatal(1,"output block reports request while busy");
        $display("PASS CHAIN CONTRACT clock=%0d stereo_frames=320 negative_clips=%0d positive_clips=%0d reset_history=1 tag_fault=1 busy_fault=1",CLOCK_HZ,negative_clips,positive_clips);$finish;
    end
    initial begin #30000000;$fatal(1,"chain contract timeout");end
endmodule
