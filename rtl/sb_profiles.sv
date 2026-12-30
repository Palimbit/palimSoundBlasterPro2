// SPDX-License-Identifier: GPL-3.0-or-later
// Menu-ready composition. Requested profile is applied only on MACHINE reset.
module sb_profiles #(parameter integer CLOCK_HZ=50000000)(
    input wire clk,reset_n,enabled,
    // 00 Creative 2.02, 01 Anchor 2.01, 10 authored HDL, 11 absent card.
    input wire [1:0] requested_profile,
    output reg [1:0] active_profile,
    output wire profile_pending,
    input wire [15:0] io_base,io_addr,
    input wire io_read,io_write,
    input wire [7:0] io_wdata,
    output wire io_selected,
    output wire [7:0] io_rdata,
    output wire dma_req,
    input wire dma_ack,
    input wire [7:0] dma_data,
    output wire irq,
    output wire signed [15:0] pcm,
    output wire pcm_valid,mailbox_overrun,unsupported,underrun,
    input wire mic_less_than_dac,midi_rx,
    output wire midi_tx,
    // External ROM owner supplies the selected bank; no ROM bytes here.
    output wire rom_profile,rom_active,
    output wire [15:0] rom_addr,
    input wire [7:0] rom_data,
    output wire oscillator_enable
);
    always @(posedge clk)if(!reset_n)active_profile<=requested_profile;
    assign profile_pending=requested_profile!=active_profile;
    wire use_mcu=active_profile==0 || active_profile==1;
    wire use_hdl=active_profile==2;
    wire live=reset_n && enabled;
    assign rom_profile=active_profile==1;
    assign rom_active=live && use_mcu;
    wire [7:0] mcu_data,hdl_data;
    wire mcu_dma,hdl_dma,mcu_irq,hdl_irq,mcu_pcm_valid,hdl_pcm_valid;
    wire signed [15:0] mcu_pcm,hdl_pcm;
    wire mcu_midi,mcu_overrun,hdl_unsupported,hdl_underrun;
    assign io_selected=enabled && (io_addr==io_base+16'h6 || io_addr==io_base+16'ha ||
        io_addr==io_base+16'hc || io_addr==io_base+16'he);
    assign io_rdata=!live?8'hff:use_mcu?mcu_data:use_hdl?hdl_data:8'hff;
    assign dma_req=live && (use_mcu?mcu_dma:use_hdl?hdl_dma:1'b0);
    assign irq=live && (use_mcu?mcu_irq:use_hdl?hdl_irq:1'b0);
    assign pcm=!live?16'sd0:use_mcu?mcu_pcm:use_hdl?hdl_pcm:16'sd0;
    assign pcm_valid=live && (use_mcu?mcu_pcm_valid:use_hdl?hdl_pcm_valid:1'b0);
    assign midi_tx=live && use_mcu?mcu_midi:1'b1;
    assign mailbox_overrun=live && use_mcu && mcu_overrun;
    assign unsupported=live && use_hdl && hdl_unsupported;
    assign underrun=live && use_hdl && hdl_underrun;
    sb_mcu #(.CLOCK_HZ(CLOCK_HZ)) mcu(
        .clk(clk),.reset_n(reset_n && enabled && use_mcu),.enabled(enabled && use_mcu),
        .io_base(io_base),.io_addr(io_addr),.io_read(io_read && use_mcu),.io_write(io_write && use_mcu),
        .io_wdata(io_wdata),.io_selected(),.io_rdata(mcu_data),.dma_req(mcu_dma),
        .dma_ack(dma_ack && live && use_mcu),.dma_data(dma_data),.irq(mcu_irq),
        .pcm(mcu_pcm),.pcm_valid(mcu_pcm_valid),.mailbox_overrun(mcu_overrun),
        .mic_less_than_dac(mic_less_than_dac),.midi_rx(midi_rx),.midi_tx(mcu_midi),
        .rom_addr(rom_addr),.rom_data(rom_data),.oscillator_enable(oscillator_enable));
    sb_dsp #(.CLOCK_HZ(CLOCK_HZ)) hdl(
        .clk(clk),.reset_n(reset_n && use_hdl),.enabled(enabled && use_hdl),
        .io_base(io_base),.io_addr(io_addr),.io_read(io_read && use_hdl),.io_write(io_write && use_hdl),
        .io_wdata(io_wdata),.io_selected(),.io_rdata(hdl_data),.dma_req(hdl_dma),
        .dma_ack(dma_ack && live && use_hdl),.dma_data(dma_data),.irq(hdl_irq),
        .pcm(hdl_pcm),.pcm_valid(hdl_pcm_valid),.unsupported(hdl_unsupported),.underrun(hdl_underrun));
endmodule
