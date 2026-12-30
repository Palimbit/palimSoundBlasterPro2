// SPDX-License-Identifier: GPL-3.0-or-later
`timescale 1ns/1ps
module sb_mixer_equiv_tb;
    parameter integer CLOCK_HZ=50000000,SAMPLE_HZ=192000;
    reg clk=0;always #(500000000.0/CLOCK_HZ)clk=~clk;
    reg reset_n=0,enabled=1,sample_enable=0;
    reg signed [31:0] dsp_volts=0,opl_volts=0,cms_left_equiv_volts=0,cms_right_equiv_volts=0;
    reg signed [31:0] sd=0,so=0,sl=0,sr=0;
    wire ready,valid,overrun,clipped,stable_ready,stable_valid,stable_clipped;
    wire signed [31:0] left_volts,right_volts,ml,mr;
    sb_mixer_equiv #(.SAMPLE_HZ(SAMPLE_HZ)) dut(.*);
    sb_mixer_equiv #(.SAMPLE_HZ(SAMPLE_HZ)) held(
        .clk(clk),.reset_n(reset_n),.enabled(enabled),.sample_enable(sample_enable),
        .dsp_volts(sd),.opl_volts(so),.cms_left_equiv_volts(sl),.cms_right_equiv_volts(sr),
        .ready(stable_ready),.valid(stable_valid),.clipped(stable_clipped),.overrun(),.left_volts(ml),.right_volts(mr));
    integer trace,segment=0,count=0,phase=0,checks=0;
    reg [223:0] last_state=0;
    wire [223:0] current_state={dut.state[0],dut.state[1],dut.state[2],dut.state[3],dut.state[4],left_volts,right_volts};
    always @(posedge clk)begin
        #2;
        if(reset_n && enabled && !valid && current_state!==last_state)$fatal(1,"state holds until valid commit");
        last_state=current_state;checks++;
    end
    task automatic step(input integer n);repeat(n)begin @(posedge clk);#3;end endtask
    task automatic restart;
        @(negedge clk);reset_n=0;sample_enable=0;step(4);
        if(current_state!==0 || overrun || valid)$fatal(1,"reset clear");
        @(negedge clk);reset_n=1;step(4);phase=0;
    endtask
    task automatic apply_sample(input integer d,input integer o,input integer l,input integer r,input integer index);
        integer interval;
        phase+=CLOCK_HZ;interval=phase/SAMPLE_HZ;phase=phase%SAMPLE_HZ;
        @(negedge clk);if(!ready)$fatal(1,"sample interval provides enough MAC cycles");
        dsp_volts=d;opl_volts=o;cms_left_equiv_volts=l;cms_right_equiv_volts=r;sd=d;so=o;sl=l;sr=r;
        sample_enable=1;step(1);if(ready || valid)$fatal(1,"capture starts transaction");
        @(negedge clk);sample_enable=0;dsp_volts=~d;opl_volts=~o;cms_left_equiv_volts=~l;cms_right_equiv_volts=~r;
        step(28);if(valid || ready)$fatal(1,"no early commit");
        step(1);if(!valid || !stable_valid || !ready || overrun)$fatal(1,"MAC commit latency or overrun");
        if({left_volts,right_volts,clipped}!=={ml,mr,stable_clipped})$fatal(1,"captured input remains isolated");
        if(segment<8 && clipped)$fatal(1,"nominal mixer does not numerically clip");
        $fdisplay(trace,"%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d",count,segment,index,d,o,l,r,
            dut.state[0],dut.state[1],dut.state[2],dut.state[3],dut.state[4],left_volts,right_volts,clipped,interval);
        count++;step(interval-30);
    endtask
    initial begin:suite
        integer d,o,l,r;reg [31:0] rng;
        trace=$fopen("trace.csv","w");$fdisplay(trace,"sample,segment,index,dsp,opl,cms_l,cms_r,opl_node,cms_l_source,cms_l_node,cms_r_source,cms_r_node,left,right,clipped,interval");
        restart();for(integer i=0;i<128;i++)apply_sample(0,0,0,0,i);
        segment=1;for(integer i=0;i<4096;i++)apply_sample(268435456,0,0,0,i);
        if(left_volts!==right_volts)$fatal(1,"DSP mono reaches both sides");
        segment=2;for(integer i=0;i<4096;i++)apply_sample(0,268435456,0,0,i);
        if(left_volts!==right_volts)$fatal(1,"OPL mono reaches both sides");
        segment=3;for(integer i=0;i<4096;i++)apply_sample(0,0,268435456,0,i);
        if(left_volts> -32'sd26843545 || right_volts>32'sd1000 || right_volts< -32'sd1000)$fatal(1,"CMS left remains left");
        segment=4;for(integer i=0;i<4096;i++)apply_sample(0,0,0,268435456,i);
        if(right_volts> -32'sd26843545 || left_volts>32'sd1000 || left_volts< -32'sd1000)$fatal(1,"CMS right remains right");
        segment=5;for(integer i=0;i<4096;i++)apply_sample(268435456,268435456,-268435456,-268435456,i);
        segment=6;for(integer i=0;i<8192;i++)begin
            d=$rtoi(134217728.0*$sin(6.283185307179586*1000*i/SAMPLE_HZ));
            o=$rtoi(134217728.0*$sin(6.283185307179586*8000*i/SAMPLE_HZ));
            l=$rtoi(134217728.0*$sin(6.283185307179586*18000*i/SAMPLE_HZ));
            r=$rtoi(134217728.0*$sin(6.283185307179586*500*i/SAMPLE_HZ));apply_sample(d,o,l,r,i);
        end
        segment=7;rng=32'h1234abcd;
        for(integer i=0;i<4096;i++)begin
            rng=rng^(rng<<13);rng=rng^(rng>>17);rng=rng^(rng<<5);d=$signed(rng)>>>2;
            rng=rng^(rng<<13);rng=rng^(rng>>17);rng=rng^(rng<<5);o=$signed(rng)>>>2;
            rng=rng^(rng<<13);rng=rng^(rng>>17);rng=rng^(rng<<5);l=$signed(rng)>>>2;
            rng=rng^(rng<<13);rng=rng^(rng>>17);rng=rng^(rng<<5);r=$signed(rng)>>>2;apply_sample(d,o,l,r,i);
        end
        segment=8;for(integer i=0;i<4096;i++)apply_sample(2113929216,2113929216,2113929216,2113929216,i);
        if(!clipped || left_volts!==32'sh80000000 || right_volts!==32'sh80000000)$fatal(1,"negative numerical range saturation");
        segment=9;for(integer i=0;i<4096;i++)apply_sample(-2113929216,-2113929216,-2113929216,-2113929216,i);
        if(!clipped || left_volts!==32'sh7fffffff || right_volts!==32'sh7fffffff)$fatal(1,"positive numerical range saturation");
        restart();segment=10;for(integer i=0;i<128;i++)apply_sample(0,0,0,0,i);
        @(negedge clk);sample_enable=1;step(2);if(!overrun)$fatal(1,"busy request raises sticky overrun");
        @(negedge clk);sample_enable=0;enabled=0;step(3);
        if(current_state!==0 || overrun || ready || valid)$fatal(1,"disable cancels transaction");
        @(negedge clk);enabled=1;step(40);if(valid || current_state!==0)$fatal(1,"disabled result cannot return");
        @(negedge clk);sample_enable=1;step(1);@(negedge clk);sample_enable=0;step(7);
        @(negedge clk);reset_n=0;step(3);@(negedge clk);reset_n=1;step(40);
        if(valid || current_state!==0)$fatal(1,"reset cancels transaction");
        $fclose(trace);$display("PASS MIXER clock=%0d rate=%0d samples=%0d checks=%0d",CLOCK_HZ,SAMPLE_HZ,count,checks);$finish;
    end
    initial begin #4000000000;$fatal(1,"mixer timeout");end
endmodule
