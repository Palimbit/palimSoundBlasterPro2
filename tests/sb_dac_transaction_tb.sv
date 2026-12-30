// SPDX-License-Identifier: GPL-3.0-or-later
`timescale 1ns/1ps
module sb_dac_transaction_tb;
    parameter integer SAMPLE_HZ=192000;
    reg clk=0;always #10 clk=~clk;
    reg reset_n=0,enabled=1,sample_enable=0,mute=0,stable_mute=0;
    reg [7:0] dac_code=0,stable_code=0;
    wire ready,valid,overrun,clipped,stable_ready,stable_valid;
    wire signed [31:0] filtered_volts,mixed_volts,coupled_volts,cap_c51,cap_c42;
    wire signed [31:0] sy,sm,sv,sz,sc;
    sb_dac_switched #(.SAMPLE_HZ(SAMPLE_HZ)) dut(.*);
    sb_dac_switched #(.SAMPLE_HZ(SAMPLE_HZ)) held(
        .clk(clk),.reset_n(reset_n),.enabled(enabled),.sample_enable(sample_enable),.mute(stable_mute),.dac_code(stable_code),
        .ready(stable_ready),.valid(stable_valid),.overrun(),.clipped(),
        .filtered_volts(sy),.mixed_volts(sm),.coupled_volts(sv),.cap_c51(sz),.cap_c42(sc));
    task automatic step(input integer n);repeat(n)begin @(posedge clk);#1;end endtask
    task automatic capture(input byte code,input bit muting);
        @(negedge clk);dac_code=code;stable_code=code;mute=muting;stable_mute=muting;sample_enable=1;step(1);
        @(negedge clk);sample_enable=0;dac_code=~code;mute=!muting;
    endtask
    task automatic compare;
        step(31);
        if(!valid || !stable_valid || !ready || overrun || clipped)$fatal(1,"transaction completes normally");
        if({filtered_volts,mixed_volts,coupled_volts,cap_c51,cap_c42}!=={sy,sm,sv,sz,sc})$fatal(1,"captured metadata remains isolated");
        step(3);
    endtask
    initial begin
        step(4);@(negedge clk);reset_n=1;step(2);
        capture(255,0);compare();if(filtered_volts==0)$fatal(1,"nonzero transaction");
        capture(128,1);compare();
        capture(255,0);step(7);@(negedge clk);reset_n=0;step(2);
        if(valid || ready || filtered_volts!==0 || coupled_volts!==0)$fatal(1,"reset cancels pending transaction");
        @(negedge clk);reset_n=1;step(40);if(valid || coupled_volts!==0)$fatal(1,"cancelled result cannot return");
        capture(255,0);step(9);@(negedge clk);enabled=0;step(2);
        if(valid || ready || mixed_volts!==0)$fatal(1,"disable cancels transaction");
        @(negedge clk);enabled=1;step(40);if(valid || mixed_volts!==0)$fatal(1,"disabled result cannot return");
        capture(255,0);compare();$display("PASS DAC TRANSACTIONS rate=%0d",SAMPLE_HZ);$finish;
    end
    initial begin #100000;$fatal(1,"transaction timeout");end
endmodule
