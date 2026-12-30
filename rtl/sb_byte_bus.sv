// SPDX-License-Identifier: GPL-3.0-or-later
// Optional serialized request/response shell, independent of fpgaMach sources.
module sb_byte_bus #(parameter integer CLOCK_HZ=50000000)(
    input wire clk, reset_n, enabled,
    input wire [15:0] io_base,
    input wire req_valid, req_io, req_write, req_inta,
    input wire [19:0] req_addr,
    input wire [7:0] req_data,
    output wire req_ready, rsp_valid, rsp_error,
    output wire [7:0] rsp_data,
    output wire next_valid,
    input wire next_ready, next_rsp, next_error,
    input wire [7:0] next_data,
    output wire dma_req, irq,
    input wire dma_ack,
    input wire [7:0] dma_data,
    output wire signed [15:0] pcm,
    output wire pcm_valid, unsupported, underrun
);
    // Claim DSP ports while disabled as an absent device; never claim OPL/CMS.
    wire [15:0] a=req_addr[15:0];
    wire selected=req_io && !req_inta && req_addr[19:16]==0 &&
        (a==io_base+16'h6 || a==io_base+16'ha ||
         a==io_base+16'hc || a==io_base+16'he);
    reg pending;
    reg [7:0] response;
    wire accept=reset_n && selected && req_valid && !pending;
    wire [7:0] read_data;
    assign req_ready=reset_n && !pending && (selected || next_ready);
    assign next_valid=reset_n && req_valid && !selected && !pending;
    assign rsp_valid=reset_n && (pending || next_rsp);
    assign rsp_data=pending?response:next_data;
    assign rsp_error=!pending && next_error;
    always @(posedge clk) begin
        if(!reset_n) begin pending<=0; response<=0; end
        else begin
            pending<=accept;
            if(accept) response<=req_write?8'h00:read_data;
        end
    end
    sb_dsp #(.CLOCK_HZ(CLOCK_HZ)) dsp(
        .clk(clk),.reset_n(reset_n),.enabled(enabled),.io_base(io_base),
        .io_read(accept && !req_write),.io_write(accept && req_write),
        .io_addr(a),.io_wdata(req_data),.io_selected(),.io_rdata(read_data),
        .dma_req(dma_req),.dma_ack(dma_ack),.dma_data(dma_data),.irq(irq),
        .pcm(pcm),.pcm_valid(pcm_valid),.unsupported(unsupported),.underrun(underrun));
endmodule
