// SPDX-License-Identifier: GPL-3.0-or-later
`timescale 1ns/1ps
module sb_mcu_iram_tb;
    reg clk=0;always #5 clk=~clk;
    reg cold_reset_n=0,enable=0,write_enable=0;
    reg [6:0] address=0;reg [7:0] data=0;
    wire [7:0] q;wire clearing;
    integer checks=0;
    sb_mcu_iram dut(.*);
    task automatic ck(input bit ok,input string msg);if(!ok)$fatal(1,"CHECK %s",msg);checks++;endtask
    task automatic tick;@(posedge clk);#1;endtask
    task automatic clear_ram;
        @(negedge clk);cold_reset_n=0;tick();
        @(negedge clk);cold_reset_n=1;
        repeat(127)begin tick();ck(clearing,"clear spans all 128 bytes");end
        tick();ck(!clearing,"clear finishes at byte 127");
        ck(q==0,"output is zero after the clear");
    endtask
    initial begin
        tick();clear_ram();enable=1;
        for(integer i=0;i<128;i++)begin
            @(negedge clk);address=7'(i);data=8'(i^8'ha5);write_enable=1;
            tick();ck(q==0,"same-edge read returns old zero");
            @(negedge clk);write_enable=0;tick();ck(q==8'(i^8'ha5),"stored byte reads back");
        end
        for(integer i=0;i<128;i+=9)begin
            @(negedge clk);address=7'(i);data=8'(i^8'h3c);write_enable=1;
            tick();ck(q==8'(i^8'ha5),"same-edge read returns the old byte");
            @(negedge clk);data=8'(i^8'ha5);
            tick();ck(q==8'(i^8'h3c),"second write reads the first");
        end
        @(negedge clk);address=7'd127;write_enable=0;tick();
        @(negedge clk);enable=0;address=0;data=8'hff;write_enable=1;
        repeat(8)tick();ck(q==8'(127^8'ha5),"disabled port retains output");
        @(negedge clk);enable=1;write_enable=0;tick();ck(q==8'ha5,"disabled write did not alter storage");
        clear_ram();
        for(integer i=0;i<128;i++)begin
            @(negedge clk);address=7'(i);write_enable=0;
            tick();ck(q==0,"cold restart removes previous firmware state");
        end
        $display("PASS IRAM checks=%0d",checks);$finish;
    end
endmodule
