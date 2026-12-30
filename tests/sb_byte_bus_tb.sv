// SPDX-License-Identifier: GPL-3.0-or-later
`timescale 1ns/1ps
module sb_byte_bus_tb;
    reg clk=0; always #5 clk=~clk;
    reg reset_n=0,enabled=1;
    reg [15:0] io_base=16'h220;
    reg req_valid=0,req_io=1,req_write=0,req_inta=0;
    reg [19:0] req_addr=0; reg [7:0] req_data=0;
    wire req_ready,rsp_valid,rsp_error,next_valid;
    wire [7:0] rsp_data;
    reg next_ready=0,next_rsp=0,next_error=0;
    reg [7:0] next_data=8'h39;
    wire dma_req,irq,pcm_valid,unsupported,underrun;
    reg dma_ack=0; reg [7:0] dma_data=0;
    wire signed [15:0] pcm;
    sb_byte_bus dut(.*);
    task automatic ck(input bit ok,input string msg); if(!ok)$fatal(1,"CHECK %s",msg); endtask
    task automatic access(input bit writing,input reg[19:0] addr,input byte data,input byte expected);
        @(negedge clk);req_valid=1;req_addr=addr;req_write=writing;req_data=data;#1;
        ck(req_ready && !next_valid,"local acceptance");
        @(posedge clk);#1;ck(rsp_valid && !rsp_error && rsp_data==expected,"registered response");
        ck(!req_ready && !next_valid,"pending response prevents new transaction");
        @(negedge clk);req_valid=0;
        @(posedge clk);#1;ck(!rsp_valid,"one response pulse");
    endtask
    initial begin
        repeat(3)@(negedge clk);reset_n=1;
        access(1,20'h226,1,0);access(1,20'h226,0,0);
        access(0,20'h22e,0,8'hff);access(0,20'h22a,0,8'haa);
        @(negedge clk);req_valid=1;req_addr=20'h388;#1;
        ck(next_valid && !req_ready,"OPL request forwards and respects downstream stall");
        next_ready=1;#1;ck(req_ready,"downstream ready propagated");
        @(negedge clk);req_valid=0;next_rsp=1;next_error=1;#1;
        ck(rsp_valid && rsp_error && rsp_data==8'h39,"downstream response intact");
        @(negedge clk);next_rsp=0;next_error=0;req_valid=1;
        req_addr=20'h1022c;#1;ck(next_valid,"high address bits never alias DSP");
        req_addr=20'h22c;req_io=0;#1;ck(next_valid,"memory address never aliases DSP");
        req_io=1;req_inta=1;#1;ck(next_valid,"INTA never reaches DSP");
        @(negedge clk);req_valid=0;req_inta=0;enabled=0;
        access(0,20'h22e,0,8'hff);
        reset_n=0;#1;ck(!req_ready && !rsp_valid && !next_valid,"reset gates bus");
        $display("PASS BYTE BUS: reset, response, stalls, absent card, OPL passthrough, aliases");
        $finish;
    end
endmodule
