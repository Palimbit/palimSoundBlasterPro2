// SPDX-License-Identifier: GPL-3.0-or-later
`timescale 1ns/1ps
module sb_opl_bus_tb;
    reg clk=0;always #10 clk=~clk;
    reg reset_n=0,aen=0,ior_n=1,iow_n=1,dack_n=1;
    reg [19:0] address=0;
    reg [7:0] write_data=0,read_data=8'h5a;
    reg dma_req=0;
    wire [15:0] io_addr;
    wire io_read,io_write,dma_ack,dma_from_device,cancel,bus_drive,iochrdy;
    wire [7:0] io_wdata,dma_data,bus_data,result;
    wire is_opl=address==20'h388 || address==20'h389 || address==20'h228 || address==20'h229;
    wire selected=is_opl || address==20'h220;
    wire available,done,error,req_valid,req_write;
    wire [19:0] req_addr;
    wire [7:0] req_data;
    reg req_ready=0,rsp_valid=0,rsp_error=0;
    reg [7:0] rsp_data=0;
    integer checks=0,issued_count=0,accepted=0,fast_count=0,dma_count=0;
    sb_isa_wait_adapter adapter(.clk(clk),.reset_n(reset_n),.enabled(1'b1),.*,
        .access_admit(!is_opl || available),.access_ready(!is_opl || done),
        .read_data(is_opl?result:read_data),.dma_read_data(8'hc3));
    sb_opl_request_bridge bridge(.clk(clk),.reset_n(reset_n),.enabled(1'b1),
        .start((io_read || io_write) && is_opl),.write(io_write),.a0(io_addr[0]),.data(io_wdata),.*);
    always @(posedge clk)begin
        if(reset_n)begin
            if((io_read || io_write) && is_opl)issued_count++;
            if(req_valid && req_ready)accepted++;
            if((io_read || io_write) && !is_opl)fast_count++;
            if(dma_ack)dma_count++;
        end
    end
    task automatic check(input bit ok,input string msg);
        if(!ok)$fatal(1,"CHECK %s issued=%0d accepted=%0d",msg,issued_count,accepted);
        checks++;
    endtask
    task automatic step(input integer n);repeat(n)begin @(posedge clk);#1;end endtask
    task automatic idle;
        @(negedge clk);ior_n=1;iow_n=1;step(1);
    endtask
    task automatic start(input integer addr,input bit writing,input byte value);
        @(negedge clk);address=20'(addr);write_data=value;ior_n=writing;iow_n=!writing;
    endtask
    task automatic complete(input byte expected,input bit writing);
        integer before_accept;
        check(iochrdy,"ISA ready only after backend reply");
        check(writing || (bus_drive && bus_data==expected),"OPL read returns backend reply");
        before_accept=accepted;step(1);
        repeat(9)begin step(1);check(iochrdy && !req_valid,"completed held ISA cycle never reissues");
            check(writing || (bus_drive && bus_data==expected),"reply remains stable through held read");end
        check(accepted==before_accept,"exactly one backend acceptance per ISA cycle");idle();
    endtask
    initial begin:suite
        integer n0,a0,f0;
        step(4);reset_n=1;step(2);
        for(integer n=0;n<32;n++)begin
            n0=issued_count;a0=accepted;req_ready=0;
            start((n%4==0)?32'h388:(n%4==1)?32'h389:(n%4==2)?32'h228:32'h229,n[0],8'(n*13));
            #1;check(!iochrdy && !bus_drive,"OPL cycle waits before first response");step(1);
            repeat(n%7+1)begin step(1);
                check(req_valid && !iochrdy && !bus_drive,"backend backpressure retains request and ISA wait");
                check(req_addr==(n[0]?20'h389:20'h388) && req_write==n[0] && req_data==8'(n*13),"remapped request metadata held");end
            @(negedge clk);req_ready=1;
            if(n%3==0)begin rsp_valid=1;rsp_data=8'(n^32'ha6);end
            step(1);@(negedge clk);req_ready=0;
            if(n%3!=0)begin
                repeat(n%5+1)begin step(1);check(!iochrdy && !bus_drive,"wait extends through response latency");end
                @(negedge clk);rsp_valid=1;rsp_data=8'(n^32'ha6);step(1);
            end
            @(negedge clk);rsp_valid=0;complete(8'(n^32'ha6),n[0]);
            check(issued_count==n0+1 && accepted==a0+1,"one issue and one acceptance");
        end
        // Backend errors complete as FF, rather than leaving the host waiting.
        start(32'h388,0,0);step(1);@(negedge clk);req_ready=1;rsp_valid=1;rsp_error=1;rsp_data=8'h00;
        step(1);@(negedge clk);req_ready=0;rsp_valid=0;rsp_error=0;
        check(error,"OPL backend error exposed");complete(8'hff,0);
        // Aborting before acceptance sends no request; an accepted abort drains.
        a0=accepted;start(32'h388,0,0);step(1);idle();step(2);
        check(available && !req_valid && accepted==a0,"unaccepted aborted cycle cancels");
        start(32'h388,0,0);step(1);@(negedge clk);req_ready=1;step(1);@(negedge clk);req_ready=0;
        idle();step(2);check(!available,"accepted aborted cycle waits to drain");
        start(32'h389,1,8'h72);step(4);check(!iochrdy && !req_valid,"new OPL access waits behind drain");
        @(negedge clk);rsp_valid=1;rsp_data=8'h11;step(1);@(negedge clk);rsp_valid=0;
        step(2);check(req_valid && req_write && req_data==8'h72 && !iochrdy,"drained stale reply never completes next cycle");
        @(negedge clk);req_ready=1;step(1);@(negedge clk);req_ready=0;rsp_valid=1;rsp_data=8'h22;
        step(1);@(negedge clk);rsp_valid=0;complete(8'h22,1);
        f0=fast_count;start(32'h220,0,0);#1;check(iochrdy && bus_drive && bus_data==8'h5a,"ordinary card read has no OPL wait");
        step(12);check(fast_count==f0+1,"ordinary held cycle issues once");idle();
        // AEN and full address filtering must not accidentally create FM writes.
        a0=accepted;n0=issued_count;aen=1;start(32'h388,1,8'h90);step(5);check(!req_valid && !bus_drive,"AEN suppresses CPU access");idle();aen=0;
        start(32'h10388,1,8'h90);step(5);idle();check(issued_count==n0 && accepted==a0,"high address is not an OPL alias");
        dma_req=1;aen=1;dack_n=0;start(32'h388,0,0);#1;
        check(dma_ack && dma_from_device && iochrdy && bus_data==8'hc3,"DMA bypasses OPL wait and remap");
        step(9);check(dma_count==1,"held DMA acknowledged once");idle();dack_n=1;aen=0;dma_req=0;
        start(32'h388,1,8'h66);step(1);reset_n=0;step(2);
        check(!req_valid && !bus_drive,"reset cancels pending request and bus drive");idle();reset_n=1;step(2);
        check(available && !done,"reset removes old completion");
        $display("PASS OPL BUS checks=%0d accepted=%0d",checks,accepted);$finish;
    end
    initial begin #1000000;$fatal(1,"OPL bus timeout");end
endmodule
