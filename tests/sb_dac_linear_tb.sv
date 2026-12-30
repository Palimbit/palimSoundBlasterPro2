// SPDX-License-Identifier: GPL-3.0-or-later
`timescale 1ns/1ps
module sb_dac_linear_tb;
    parameter integer CLOCK_HZ=50000000,SAMPLE_HZ=192000;
    localparam realtime HALF_NS=500000000.0/CLOCK_HZ;
    reg clk=0;always #(HALF_NS)clk=~clk;
    reg reset_n=0,enabled=1,sample_enable=0;
    reg [7:0] dac_code=0;
    wire signed [23:0] filtered_volts,mixed_volts;
    wire filtered_valid,valid,filter_clipped,mixer_clipped;
    sb_dac_linear #(.SAMPLE_HZ(SAMPLE_HZ)) dut(.*);
    integer trace,count=0,phase=0,segment=0,checks=0;
    reg signed [23:0] last_filter=0,last_mix=0;
    always @(posedge clk)begin
        #2;
        if(reset_n && enabled)begin
            if(!filtered_valid && filtered_volts!==last_filter)$fatal(1,"filter holds between samples");
            if(!valid && mixed_volts!==last_mix)$fatal(1,"mixer holds between samples");
            if(filter_clipped || mixer_clipped)$fatal(1,"normal DAC range must not clip");
        end
        last_filter=filtered_volts;last_mix=mixed_volts;checks++;
    end
    task automatic step(input integer n);repeat(n)begin @(posedge clk);#3;end endtask
    task automatic sample_code(input integer code,input integer index,input integer hz);
        integer interval;
        phase+=CLOCK_HZ;interval=phase/SAMPLE_HZ;phase=phase%SAMPLE_HZ;
        @(negedge clk);dac_code=8'(code);sample_enable=1;
        step(1);if(!filtered_valid || valid)$fatal(1,"first-stage latency");
        @(negedge clk);sample_enable=0;step(1);
        if(!valid || filtered_valid)$fatal(1,"second-stage latency");
        $fdisplay(trace,"%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d",count,segment,index,hz,dac_code,filtered_volts,mixed_volts,interval);
        count++;step(interval-2);
    endtask
    task automatic restart;
        @(negedge clk);reset_n=0;sample_enable=0;step(4);
        if(filtered_volts!==0 || mixed_volts!==0 || valid || filtered_valid)$fatal(1,"cold clear");
        @(negedge clk);reset_n=1;step(4);phase=0;
    endtask
    initial begin:suite
        integer hz,code;reg [31:0] rng;
        trace=$fopen("trace.csv","w");$fdisplay(trace,"sample,segment,index,frequency,code,filtered,mixed,interval");
        restart();
        for(integer i=0;i<1024;i++)sample_code(0,i,0);
        segment=1;restart();for(integer i=0;i<4096;i++)sample_code(i==0?255:0,i,0);
        segment=2;restart();for(integer i=0;i<4096;i++)sample_code(255,i,0);
        segment=3;restart();
        for(integer c=0;c<256;c++)for(integer i=0;i<512;i++)sample_code(c,c*512+i,0);
        for(integer t=0;t<7;t++)begin
            case(t)0:hz=100;1:hz=1000;2:hz=3000;3:hz=4000;4:hz=8000;5:hz=12000;default:hz=18000;endcase
            segment=4+t;restart();
            for(integer i=0;i<8192;i++)begin
                code=128+$rtoi(60.0*$sin(6.283185307179586*hz*i/SAMPLE_HZ));sample_code(code,i,hz);
            end
        end
        segment=11;restart();rng=32'h1234abcd;
        for(integer i=0;i<4096;i++)begin rng=rng^(rng<<13);rng=rng^(rng>>17);rng=rng^(rng<<5);sample_code(int'(rng[7:0]),i,0);end
        @(negedge clk);enabled=0;step(4);
        if(filtered_volts!==0 || mixed_volts!==0 || valid)$fatal(1,"disable clears state");
        enabled=1;step(4);
        segment=12;for(integer i=0;i<1024;i++)sample_code(0,i,0);
        $fclose(trace);$display("PASS DAC LINEAR clock=%0d sample_rate=%0d samples=%0d checks=%0d",CLOCK_HZ,SAMPLE_HZ,count,checks);$finish;
    end
    initial begin #4000000000;$fatal(1,"linear path timeout");end
endmodule
