// SPDX-License-Identifier: GPL-3.0-or-later
`timescale 1ns/1ps
module sb_dac_switched_tb;
    parameter integer CLOCK_HZ=50000000,SAMPLE_HZ=192000;
    reg clk=0;always #(500000000.0/CLOCK_HZ)clk=~clk;
    reg reset_n=0,enabled=1,sample_enable=0,mute=0;
    reg [7:0] dac_code=0;
    wire ready,valid,overrun,clipped;
    wire signed [31:0] filtered_volts,mixed_volts,coupled_volts,cap_c51,cap_c42;
    sb_dac_switched #(.SAMPLE_HZ(SAMPLE_HZ)) dut(.*);
    integer trace,segment=0,count=0,phase=0,checks=0;
    reg [159:0] last_state=0;
    always @(posedge clk)begin
        #2;
        if(reset_n && enabled)begin
            if(!valid && {cap_c51,filtered_volts,mixed_volts,cap_c42,coupled_volts}!==last_state)$fatal(1,"state holds until valid commit");
            if(clipped)$fatal(1,"nominal switched path does not clip");
        end
        last_state={cap_c51,filtered_volts,mixed_volts,cap_c42,coupled_volts};checks++;
    end
    task automatic step(input integer n);repeat(n)begin @(posedge clk);#3;end endtask
    task automatic restart;
        @(negedge clk);reset_n=0;sample_enable=0;step(4);
        if(filtered_volts!==0 || mixed_volts!==0 || coupled_volts!==0 || overrun || valid)$fatal(1,"cold clear");
        @(negedge clk);reset_n=1;step(4);phase=0;
    endtask
    task automatic apply_sample(input integer code,input bit muting,input integer index);
        integer interval;
        phase+=CLOCK_HZ;interval=phase/SAMPLE_HZ;phase=phase%SAMPLE_HZ;
        @(negedge clk);if(!ready)$fatal(1,"sample interval provides enough MAC cycles");
        dac_code=8'(code);mute=muting;sample_enable=1;step(1);
        if(ready || valid)$fatal(1,"capture starts transaction");
        @(negedge clk);sample_enable=0;
        step(30);if(valid || ready)$fatal(1,"no early commit");
        step(1);if(!valid || !ready || overrun)$fatal(1,"MAC commit latency or overrun");
        if(muting && cap_c51!==-filtered_volts)$fatal(1,"ideal clamp establishes C51=-C35");
        $fdisplay(trace,"%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d",count,segment,index,dac_code,mute,
            cap_c51,filtered_volts,mixed_volts,cap_c42,coupled_volts,interval);
        count++;step(interval-32);
    endtask
    initial begin:suite
        integer code,hz;reg [31:0] rng;
        trace=$fopen("trace.csv","w");$fdisplay(trace,"sample,segment,index,code,mute,z,filtered,mixed,coupling_cap,coupled,interval");
        restart();for(integer i=0;i<256;i++)apply_sample(0,0,i);
        segment=1;for(integer i=0;i<SAMPLE_HZ/20;i++)apply_sample(255,0,i);
        segment=2;for(integer i=0;i<SAMPLE_HZ/20;i++)apply_sample(255,1,i);
        segment=3;for(integer i=0;i<SAMPLE_HZ/20;i++)apply_sample(255,0,i);
        if($test$plusargs("SHORT"))begin $fclose(trace);$display("PASS SHORT SWITCHED");$finish;end
        for(integer t=0;t<3;t++)begin
            segment=4+t;hz=t==0?1000:(t==1?8000:18000);
            for(integer i=0;i<4096;i++)begin code=128+$rtoi(60.0*$sin(6.283185307179586*hz*i/SAMPLE_HZ));apply_sample(code,0,i);end
        end
        segment=7;rng=32'h1234abcd;
        for(integer i=0;i<4096;i++)begin rng=rng^(rng<<13);rng=rng^(rng>>17);rng=rng^(rng<<5);apply_sample(int'(rng[7:0]),i%7<3,i);end
        segment=9;for(integer i=0;i<SAMPLE_HZ/2;i++)apply_sample(0,1,i);
        restart();segment=8;for(integer i=0;i<256;i++)apply_sample(0,0,i);
        // A request while the shared MAC is busy is reported, not silently lost.
        @(negedge clk);sample_enable=1;dac_code=255;step(1);step(1);
        if(!overrun)$fatal(1,"busy request raises sticky overrun");
        @(negedge clk);sample_enable=0;step(40);
        @(negedge clk);enabled=0;step(4);
        if(coupled_volts!==0 || filtered_volts!==0 || overrun || ready)$fatal(1,"disable clear");
        @(negedge clk);enabled=1;step(4);
        segment=10;for(integer i=0;i<256;i++)apply_sample(0,0,i);
        $fclose(trace);$display("PASS DAC SWITCHED clock=%0d rate=%0d samples=%0d checks=%0d",CLOCK_HZ,SAMPLE_HZ,count,checks);$finish;
    end
    initial begin #4000000000;$fatal(1,"switched path timeout");end
endmodule
