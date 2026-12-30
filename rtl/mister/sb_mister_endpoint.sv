// SPDX-License-Identifier: GPL-3.0-or-later
// Sound-clock executor. Pulse each card access once; await the existing OPL
// backend response before answering a CPU read or accepting another command.
module sb_mister_endpoint(
    input wire clk,reset_n,
    input wire command_valid,
    input wire [26:0] command_data,
    output wire command_ready,
    output wire [8:0] response_data,
    output wire [15:0] io_addr,
    output wire io_read,io_write,
    output wire [7:0] io_wdata,
    input wire [7:0] io_rdata,
    input wire dma_req,
    output wire dma_ack,dma_from_device,
    output wire [7:0] dma_data,
    input wire [7:0] dma_rdata,
    input wire opl_read,opl_write,opl_a0,
    input wire [7:0] opl_wdata,
    output wire [7:0] opl_rdata,
    input wire opl_enabled,
    output wire opl_req_valid,opl_req_write,
    output wire [19:0] opl_req_addr,
    output wire [7:0] opl_req_data,
    input wire opl_req_ready,opl_rsp_valid,opl_rsp_error,
    input wire [7:0] opl_rsp_data,
    output reg fault=0
);
    localparam IDLE=0,FIRE=1,WAIT_OPL=2,REPLY=3;
    reg [1:0] state=IDLE;
    reg [26:0] held=0;
    reg [8:0] response=0;
    wire opl_available,opl_done,opl_error;
    wire needs_opl=opl_enabled && !held[26] &&
        (held[23:9]==15'h1c4 || held[23:9]==15'h114);
    // OPL base alias is 228h/229h; held[23:8] is the 16-bit port.
    wire fire_cpu=state==FIRE && !held[26] && (!needs_opl || opl_available);
    wire fire_dma=state==FIRE && held[26] && dma_req;
    wire fire=fire_cpu || fire_dma;
    assign io_addr=held[23:8];assign io_wdata=held[7:0];
    assign io_read=fire_cpu && !held[24];
    assign io_write=fire_cpu && held[24];
    assign dma_ack=fire_dma;
    assign dma_from_device=held[25];assign dma_data=held[7:0];
    assign command_ready=reset_n && state==REPLY;
    assign response_data=response;
    sb_opl_request_bridge bridge(.clk(clk),.reset_n(reset_n),.enabled(opl_enabled),
        .start(opl_read || opl_write),.write(opl_write),.a0(opl_a0),.data(opl_wdata),.cancel(1'b0),
        .available(opl_available),.done(opl_done),.result(opl_rdata),.error(opl_error),
        .req_valid(opl_req_valid),.req_write(opl_req_write),.req_addr(opl_req_addr),.req_data(opl_req_data),
        .req_ready(opl_req_ready),.rsp_valid(opl_rsp_valid),.rsp_error(opl_rsp_error),.rsp_data(opl_rsp_data));
    always @(posedge clk or negedge reset_n)begin
        if(!reset_n)begin state<=IDLE;held<=0;response<=0;fault<=0;end
        else case(state)
            IDLE:if(command_valid)begin held<=command_data;state<=FIRE;end
            FIRE:if(fire)begin
                if(held[26])begin response<={1'b0,dma_rdata};state<=REPLY;end
                else if(opl_read || opl_write)state<=WAIT_OPL;
                else begin response<={1'b0,io_rdata};state<=REPLY;end
            end
            WAIT_OPL:if(opl_done)begin response<={opl_error,opl_rdata};fault<=fault || opl_error;state<=REPLY;end
            REPLY:if(command_valid)state<=IDLE;
        endcase
    end
endmodule
