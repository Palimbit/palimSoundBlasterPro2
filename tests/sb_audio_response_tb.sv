// SPDX-License-Identifier: GPL-3.0-or-later
`timescale 1ns/1ps
// Synthetic electrical inputs; no native sound engines or firmware.
module sb_audio_response_tb;
    parameter integer CLOCK_HZ=50000000,GRID_HZ=384000,PCM_HZ=48000;
    reg clk=0;always #10 clk=~clk;
    reg reset_n=0,enabled=0,mute=1;reg [7:0] dac_code=0;
    reg signed [31:0] opl_volts=0,cms_left_volts=0;
    wire valid,pcm_clipped,fault,intermediate_clip;
    wire signed [15:0] pcm_left,pcm_right;wire [31:0] pcm_frame,pcm_source_tag;
    sb_audio_chain #(.CLOCK_HZ(CLOCK_HZ),.GRID_HZ(GRID_HZ),.PCM_HZ(PCM_HZ)) dut(
        .clk(clk),.reset_n(reset_n),.enabled(enabled),.dac_code(dac_code),.mute(mute),.opl_volts(opl_volts),
        .cms_left_volts(cms_left_volts),.cms_right_volts(32'sd0),.volume_setting(2'd3),.*);
    integer source_id=0,frequency=750,frames=4096,cycle=0,fd,events,old_code=-1,old_cms=1;
    real phase,value;longint sample_index;
    function automatic integer nearest(input real x);
        return x<0 ? -integer'($floor(-x+0.5)) : integer'($floor(x+0.5));
    endfunction
    always @(negedge clk)if(enabled)begin
        if(source_id==0)begin
            // Actual held and quantized DAC writes, not a per-clock event flood.
            sample_index=(64'(cycle)*48000)/64'(CLOCK_HZ);
            phase=6.2831853071795864769*frequency*real'(sample_index)/48000.0;
            dac_code=8'(128+nearest(64.0*$sin(phase)));mute=0;
        end else if(source_id==1)begin
            phase=6.2831853071795864769*frequency*(real'(cycle)+0.5)/CLOCK_HZ;
            opl_volts=nearest(134217728.0*$sin(phase));
        end else if(source_id==2)begin
            phase=6.2831853071795864769*frequency*(real'(cycle)+0.5)/CLOCK_HZ;
            cms_left_volts=nearest(-134217728.0+134217728.0*$sin(phase));
        end else begin
            // Synthetic maximum-frequency CMS-like rectangle, deliberately not a native chip test.
            phase=7159090.0*(real'(cycle)+0.5)/(1024.0*CLOCK_HZ);
            cms_left_volts=(phase-$floor(phase)<0.5) ? -32'sd44212899 : 32'sd0;
        end
    end
    always @(posedge clk)begin
        if(enabled && reset_n)begin
            cycle++;
            if(integer'(dac_code)!=old_code || cms_left_volts!=old_cms)begin
                if(source_id==0 || source_id==3)$fwrite(events,"%0d,%0d,%0d\n",cycle,dac_code,$signed(cms_left_volts));
                old_code=integer'(dac_code);old_cms=cms_left_volts;
            end
        end
        #1;
        if(enabled && reset_n)begin
            if(fault || intermediate_clip || pcm_clipped)$fatal(1,"response unexpected fault or clipping");
            if(valid)begin
                if(pcm_source_tag!=(pcm_frame+1)*(1536000/PCM_HZ)-1)$fatal(1,"response timestamp");
                if(source_id!=2 && source_id!=3 && pcm_left!=pcm_right)$fatal(1,"response mono stereo equality");
                $fwrite(fd,"%0d,%0d,%0d,%0d,%0d,%0d\n",pcm_frame,pcm_source_tag,$signed(dut.fir_l),$signed(dut.fir_r),$signed(pcm_left),$signed(pcm_right));
                if(pcm_frame==frames+127)begin
                    $fclose(fd);$fclose(events);
                    $display("PASS RESPONSE clock=%0d grid=%0d pcm=%0d source=%0d frequency=%0d frames=%0d",CLOCK_HZ,GRID_HZ,PCM_HZ,source_id,frequency,frames+128);$finish;
                end
            end
        end
    end
    initial begin
        if(!$value$plusargs("SOURCE=%d",source_id))source_id=0;
        if(!$value$plusargs("FREQUENCY=%d",frequency))frequency=750;
        if(!$value$plusargs("FRAMES=%d",frames))frames=4096;
        fd=$fopen("pcm.csv","w");events=$fopen("events.csv","w");
        if(fd==0 || events==0)$fatal(1,"response trace files");
        $fwrite(fd,"frame,tag,fir_l,fir_r,pcm_l,pcm_r\n");$fwrite(events,"cycle,code,cms\n");
        repeat(4)@(posedge clk);#2;reset_n=1;enabled=1;
    end
    initial begin #200000000;$fatal(1,"response timeout");end
endmodule
