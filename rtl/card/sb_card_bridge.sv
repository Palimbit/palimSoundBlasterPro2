// SPDX-License-Identifier: GPL-3.0-or-later
// Synchronous model of the two mailboxes and IRQ/DRQ latches around the MCU.
// Duplex companion for full-card development; no DSP commands decoded here.
module sb_card_bridge(
    input wire clk, reset_n, enabled,
    input wire [15:0] io_base, io_addr,
    input wire io_read,io_write,
    input wire [7:0] io_wdata,
    output wire io_selected,
    output reg [7:0] io_rdata,
    output wire mcu_reset,
    input wire [7:0] p1_out,p2_out,p3_out,
    output wire [7:0] p2_in,
    input wire mic_less_than_dac,
    input wire movx_read,movx_write,
    input wire [7:0] movx_wdata,
    output wire [7:0] movx_rdata,
    output wire dma_req,
    input wire dma_ack,
    input wire [7:0] dma_data,
    input wire dma_from_device,
    output wire [7:0] dma_rdata,
    output reg irq,
    output wire signed [15:0] pcm,
    output reg pcm_valid,
    output reg mailbox_overrun
);
    reg dsp_reset,dav_dsp,dav_pc,drq_latch;
    reg [7:0] to_dsp,to_pc,p1_old;
    reg irequest_old,drequest_old;
    wire a_reset=io_addr==io_base+16'h6;
    wire a_data=io_addr==io_base+16'ha;
    wire a_write=io_addr==io_base+16'hc;
    wire a_status=io_addr==io_base+16'he;
    assign io_selected=enabled && (a_reset || a_data || a_write || a_status);
    wire wr=io_selected && io_write && !io_read;
    wire rd=io_selected && io_read && !io_write;
    wire reset_write=wr && a_reset && io_wdata[0];
    assign mcu_reset=!reset_n || !enabled || dsp_reset || reset_write;
    assign movx_rdata=to_dsp;
    assign p2_in={dav_dsp,dav_pc,mic_less_than_dac,5'b11111};
    assign dma_req=!mcu_reset && !p3_out[4] && drq_latch;
    wire dma_transfer=dma_req && dma_ack;
    wire dma_input=dma_transfer && !dma_from_device;
    wire dma_output=dma_transfer && dma_from_device;
    assign dma_rdata=to_pc;
    assign pcm=(mcu_reset || p2_out[0])?16'sd0:$signed({p1_out ^ 8'h80,8'h00});
    always @* begin
        io_rdata=8'hff;
        if(io_selected) begin
            if(a_data)io_rdata=to_pc;
            if(a_write)io_rdata={mcu_reset || p3_out[3] || dav_dsp,7'h7f};
            if(a_status)io_rdata={dav_pc,7'h7f};
        end
    end
    always @(posedge clk) begin
        pcm_valid<=0;
        if(!reset_n || !enabled) dsp_reset<=1;
        else if(wr && a_reset)dsp_reset<=io_wdata[0];
        if(mcu_reset)begin
            dav_dsp<=0;dav_pc<=0;drq_latch<=0;irq<=0;
            to_dsp<=0;to_pc<=0;mailbox_overrun<=0;
            irequest_old<=1;drequest_old<=1;p1_old<=8'h80;
        end else begin
            irequest_old<=p3_out[2];drequest_old<=p3_out[5];p1_old<=p1_out;
            pcm_valid<=p1_out!=p1_old;
            if(rd && a_status)irq<=0;
            if(!irequest_old && p3_out[2])irq<=1;
            if(!drequest_old && p3_out[5])drq_latch<=1;
            if(dma_transfer)drq_latch<=0;
            if(movx_read)dav_dsp<=0;
            if((rd && a_data) || dma_output)dav_pc<=0;
            if(movx_write)begin
                if(dav_pc && !((rd && a_data) || dma_output))mailbox_overrun<=1;
                to_pc<=movx_wdata;dav_pc<=1;
            end
            if((wr && a_write) || dma_input)begin
                if(dav_dsp && !movx_read)mailbox_overrun<=1;
                if((wr && a_write) && dma_input)mailbox_overrun<=1;
                to_dsp<=dma_input?dma_data:io_wdata;dav_dsp<=1;
            end
        end
    end
endmodule
