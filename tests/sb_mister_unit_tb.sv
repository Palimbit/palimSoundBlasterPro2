// SPDX-License-Identifier: GPL-3.0-or-later
`timescale 1ns/1ps
module sb_mister_unit_tb;
    reg src_clk=0,dst_clk=0;
    always #10 src_clk=~src_clk;
    initial begin #3;forever #17.778 dst_clk=~dst_clk;end
    reg src_reset_n=0,dst_reset_n=0,src_valid=0;
    reg [26:0] src_data=0;
    wire src_ready,src_response_valid,dst_valid;
    wire [26:0] dst_data;
    wire [8:0] src_response;
    reg [4:0] delay_count=0;
    wire dst_ready=delay_count==dst_data[4:0];
    wire [8:0] dst_response=dst_data[8:0]^dst_data[17:9]^9'h1a5;
    always @(posedge dst_clk)begin
        if(!dst_reset_n || !dst_valid || dst_ready)delay_count<=0;
        else delay_count<=delay_count+1'b1;
    end
    sb_cdc_request dut(.*);
    reg [8:0] codes=0;
    wire signed [31:0] volts;
    sb_cms_scale scaler(.*);
    integer responses=0;
    task automatic transfer(input integer n);
        reg [8:0] expected;integer timeout;
        @(negedge src_clk);src_data=27'(n*7919+123);src_valid=1;
        expected=src_data[8:0]^src_data[17:9]^9'h1a5;
        if(!src_ready)$fatal(1,"CDC ready before request");
        @(posedge src_clk);@(negedge src_clk);src_valid=0;
        timeout=10000;
        while(!src_response_valid && timeout>0)begin @(negedge src_clk);timeout--;end
        if(timeout==0 || src_response!=expected)$fatal(1,"CDC coherent response");
        responses++;
    endtask
    initial begin
        for(integer n=0;n<=510;n++)begin
            codes=9'(n);#1;
            if($signed(volts)!=-64'(((64'(n)<<28)+127)/255))$fatal(1,"CMS exact scale n=%0d",n);
        end
        repeat(5)@(negedge src_clk);src_reset_n=1;
        repeat(4)@(negedge dst_clk);dst_reset_n=1;
        for(integer n=0;n<1000;n++)transfer(n);
        // Cancel a request with a common asynchronous assertion, then release
        // the two sides on different clocks. No stale acknowledgement may leak.
        @(negedge src_clk);src_data=27'h123456;src_valid=1;
        @(posedge src_clk);#2;src_reset_n=0;dst_reset_n=0;src_valid=0;
        repeat(3)@(negedge src_clk);src_reset_n=1;
        repeat(5)@(negedge dst_clk);dst_reset_n=1;
        for(integer n=1000;n<1200;n++)transfer(n);
        $display("PASS MISTER UNIT cdc_responses=%0d cms_sums=511 cancelled=1",responses);$finish;
    end
endmodule
