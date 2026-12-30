// SPDX-License-Identifier: GPL-3.0-or-later
`timescale 1ns/1ps
module sb_audio_normalize_tb;
    parameter integer CLOCK_HZ=50000000;
    reg clk=0;always #(500000000.0/CLOCK_HZ)clk=~clk;
    reg reset_n=0,enabled=1,sample_enable=0;
    reg signed [31:0] left_volts=0,right_volts=0;
    wire [3:0] ready,valid,clip_left,clip_right,clipped;
    wire signed [15:0] left[0:3],right[0:3];
    for(genvar s=0;s<4;s++)begin:instances
        sb_audio_normalize #(.FS_POW(s)) dut(.clk(clk),.reset_n(reset_n),.enabled(enabled),.sample_enable(sample_enable),
            .left_volts(left_volts),.right_volts(right_volts),.ready(ready[s]),.valid(valid[s]),
            .clip_left(clip_left[s]),.clip_right(clip_right[s]),.clipped(clipped[s]),.left(left[s]),.right(right[s]));
    end
    integer trace,count=0,segment=0;
    task automatic step(input integer n);repeat(n)begin @(posedge clk);#2;end endtask
    function automatic integer limit32(input longint value);
        if(value>64'sd2147483647)return 2147483647;
        if(value< -64'sd2147483648)return -2147483648;
        return int'(value);
    endfunction
    task automatic apply_sample(input integer a,input integer b,input integer scale);
        @(negedge clk);left_volts=a;right_volts=b;sample_enable=1;step(1);
        if(ready!==4'b1111 || valid!==4'b1111)$fatal(1,"sample accepted in one edge");
        if(clipped!==(clip_left | clip_right))$fatal(1,"per-channel clip flags");
        $fdisplay(trace,"%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d",count,segment,scale,a,b,$signed(left[scale]),$signed(right[scale]),clip_left[scale],clip_right[scale]);count++;
    endtask
    task automatic gap(input integer scale);
        reg signed [15:0] a,b;
        a=left[scale];b=right[scale];@(negedge clk);sample_enable=0;left_volts=~left_volts;right_volts=~right_volts;
        step(3);if(valid!==0 || left[scale]!==a || right[scale]!==b)$fatal(1,"gap holds sample and suppresses valid");
    endtask
    initial begin:suite
        longint v,half;reg [31:0] rng;integer a,b;
        trace=$fopen("trace.csv","w");$fdisplay(trace,"sample,segment,scale,in_l,in_r,out_l,out_r,clip_l,clip_r");
        step(4);if(valid!==0 || ready!==0 || left[0]!==0)$fatal(1,"reset clear");
        @(negedge clk);reset_n=1;step(2);
        // Every PCM16 code at its exact center, at each of the four scales.
        segment=1;
        for(integer s=0;s<4;s++)begin
            for(integer q=-32768;q<=32767;q++)begin
                v=64'(q) <<< (13+s);apply_sample(limit32(v),limit32(-v),s);
            end
            gap(s);
        end
        // Half-LSB transitions: near zero, both rails and regular interior codes.
        segment=2;
        for(integer s=0;s<4;s++)begin
            half=64'sd1 << (12+s);
            for(integer q=-32769;q<=32768;q++)if((q>=-8 && q<=8) || q<=-32760 || q>=32760 || q%257==0)begin
                for(integer delta=-1;delta<=1;delta++)begin
                    v=(64'(q) <<< (13+s))+half+64'(delta);apply_sample(limit32(v),limit32(-v),s);
                end
            end
            gap(s);
        end
        segment=3;rng=32'h1234abcd;
        for(integer i=0;i<8192;i++)begin
            rng=rng^(rng<<13);rng=rng^(rng>>17);rng=rng^(rng<<5);a=$signed(rng);
            rng=rng^(rng<<13);rng=rng^(rng>>17);rng=rng^(rng<<5);b=$signed(rng);apply_sample(a,b,i%4);
        end
        segment=4;
        for(integer s=0;s<4;s++)begin
            apply_sample(-2147483648,2147483647,s);apply_sample(0,0,s);gap(s);
        end
        apply_sample(268435456,-268435456,2);
        @(negedge clk);enabled=0;step(2);
        if(ready!==0 || valid!==0 || left[2]!==0 || right[2]!==0 || clipped!==0)$fatal(1,"disable clear");
        @(negedge clk);enabled=1;sample_enable=0;step(2);
        if(valid!==0 || left[2]!==0)$fatal(1,"disabled sample does not return");
        segment=5;apply_sample(0,0,2);
        @(negedge clk);reset_n=0;step(2);
        if(valid!==0 || ready!==0 || left[2]!==0 || right[2]!==0)$fatal(1,"reset clears after streaming");
        $fclose(trace);$display("PASS NORMALIZE clock=%0d frames=%0d four scales",CLOCK_HZ,count);$finish;
    end
    initial begin #1000000000;$fatal(1,"normalize timeout");end
endmodule
