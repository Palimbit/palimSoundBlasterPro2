// SPDX-License-Identifier: GPL-3.0-or-later
`timescale 1ns/1ps
module sb_dac_volume_tb;
    parameter integer CLOCK_HZ=50000000,SAMPLE_HZ=192000;
    reg clk=0;always #(500000000.0/CLOCK_HZ)clk=~clk;
    reg reset_n=0,enabled=1,sample_enable=0,mute=0,stable_mute=0;
    reg [7:0] dac_code=0,stable_code=0;
    reg [1:0] volume_setting=3,stable_volume=3;
    wire ready,valid,overrun,clipped,stable_ready,stable_valid;
    wire signed [31:0] filtered_volts,mixed_volts,coupled_volts,cap_c51,cap_c42,cap_c1,input_volts;
    wire signed [31:0] sy,sm,st,sz,sc,sw,sv;
    sb_dac_volume #(.SAMPLE_HZ(SAMPLE_HZ)) dut(.*);
    sb_dac_volume #(.SAMPLE_HZ(SAMPLE_HZ)) held(
        .clk(clk),.reset_n(reset_n),.enabled(enabled),.sample_enable(sample_enable),.mute(stable_mute),.dac_code(stable_code),.volume_setting(stable_volume),
        .ready(stable_ready),.valid(stable_valid),.overrun(),.clipped(),
        .filtered_volts(sy),.mixed_volts(sm),.coupled_volts(st),.cap_c51(sz),.cap_c42(sc),.cap_c1(sw),.input_volts(sv));
    integer trace,segment=0,count=0,phase=0,checks=0;
    reg [223:0] last_state=0;
    always @(posedge clk)begin
        #2;
        if(reset_n && enabled)begin
            if(!valid && {cap_c51,filtered_volts,mixed_volts,cap_c42,coupled_volts,cap_c1,input_volts}!==last_state)$fatal(1,"state holds until valid commit");
            if(clipped)$fatal(1,"nominal loaded path does not clip");
        end
        last_state={cap_c51,filtered_volts,mixed_volts,cap_c42,coupled_volts,cap_c1,input_volts};checks++;
    end
    task automatic step(input integer n);repeat(n)begin @(posedge clk);#3;end endtask
    task automatic restart;
        @(negedge clk);reset_n=0;sample_enable=0;step(4);
        if(last_state!==0 || overrun || valid)$fatal(1,"cold clear");
        @(negedge clk);reset_n=1;step(4);phase=0;
    endtask
    task automatic apply_sample(input integer code,input bit muting,input integer setting,input integer index);
        integer interval;
        phase+=CLOCK_HZ;interval=phase/SAMPLE_HZ;phase=phase%SAMPLE_HZ;
        @(negedge clk);if(!ready)$fatal(1,"sample interval provides enough MAC cycles");
        dac_code=8'(code);stable_code=8'(code);mute=muting;stable_mute=muting;volume_setting=2'(setting);stable_volume=2'(setting);
        sample_enable=1;step(1);if(ready || valid)$fatal(1,"capture starts transaction");
        @(negedge clk);sample_enable=0;
        // Only the first instance sees these changes during the MAC.
        dac_code=~8'(code);mute=!muting;volume_setting=~2'(setting);
        step(49);if(valid || ready)$fatal(1,"no early commit");
        step(1);if(!valid || !stable_valid || !ready || overrun)$fatal(1,"MAC commit latency or overrun");
        if({cap_c51,filtered_volts,mixed_volts,cap_c42,coupled_volts,cap_c1,input_volts}!=={sz,sy,sm,sc,st,sw,sv})$fatal(1,"captured metadata remains isolated");
        if(muting && cap_c51!==-filtered_volts)$fatal(1,"ideal clamp establishes C51=-C35");
        $fdisplay(trace,"%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d",count,segment,index,code,muting,setting,
            cap_c51,filtered_volts,mixed_volts,cap_c42,coupled_volts,cap_c1,input_volts,interval);
        count++;step(interval-51);
    endtask
    initial begin:suite
        integer code,hz;reg [31:0] rng;
        trace=$fopen("trace.csv","w");$fdisplay(trace,"sample,segment,index,code,mute,setting,z,filtered,mixed,coupling_cap,coupled,input_cap,input,interval");
        restart();for(integer i=0;i<128;i++)apply_sample(0,0,3,i);
        segment=1;for(integer i=0;i<SAMPLE_HZ/25;i++)apply_sample(255,0,3,i);
        segment=2;for(integer i=0;i<SAMPLE_HZ/25;i++)apply_sample(255,1,2,i);
        segment=3;for(integer i=0;i<SAMPLE_HZ/25;i++)apply_sample(255,0,2,i);
        for(integer t=0;t<2;t++)begin
            segment=4+t;hz=t==0?18000:1000;
            for(integer i=0;i<4096;i++)begin code=128+$rtoi(60.0*$sin(6.283185307179586*hz*i/SAMPLE_HZ));apply_sample(code,0,t==0?1:3,i);end
        end
        segment=6;rng=32'h1234abcd;
        for(integer i=0;i<4096;i++)begin rng=rng^(rng<<13);rng=rng^(rng>>17);rng=rng^(rng<<5);apply_sample(int'(rng[7:0]),i%7<3,(i/64)%4,i);end
        segment=7;for(integer i=0;i<SAMPLE_HZ/10;i++)apply_sample(255,0,0,i);
        segment=8;for(integer i=0;i<3*SAMPLE_HZ/10;i++)apply_sample(0,1,3,i);
        restart();segment=9;for(integer i=0;i<128;i++)apply_sample(0,0,3,i);
        // Busy requests are sticky-reported; reset/disable cancel pending MACs.
        @(negedge clk);sample_enable=1;dac_code=255;stable_code=255;step(2);
        if(!overrun)$fatal(1,"busy request raises sticky overrun");
        @(negedge clk);sample_enable=0;enabled=0;step(3);
        if(last_state!==0 || overrun || ready || valid)$fatal(1,"disable cancels transaction");
        @(negedge clk);enabled=1;step(60);if(valid || last_state!==0)$fatal(1,"disabled result cannot return");
        segment=10;for(integer i=0;i<128;i++)apply_sample(0,0,3,i);
        @(negedge clk);sample_enable=1;step(1);@(negedge clk);sample_enable=0;step(7);
        @(negedge clk);reset_n=0;step(3);if(last_state!==0 || valid || ready)$fatal(1,"reset cancels transaction");
        @(negedge clk);reset_n=1;step(60);if(valid || last_state!==0)$fatal(1,"cancelled result cannot return");
        $fclose(trace);$display("PASS DAC VOLUME clock=%0d rate=%0d samples=%0d checks=%0d",CLOCK_HZ,SAMPLE_HZ,count,checks);$finish;
    end
    initial begin #4000000000;$fatal(1,"volume path timeout");end
endmodule
