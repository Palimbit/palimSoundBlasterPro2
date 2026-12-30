// SPDX-License-Identifier: GPL-3.0-or-later
// Local composition with the existing independently licensed OPL2 block.
// External sources are consumed read-only; no OPL2 source is copied here.
module sb_card_opl_system #(parameter integer CLOCK_HZ=50000000,INTERNAL_CMS=1)(
    input wire clk,reset_n,
    input wire [1:0] requested_profile,
    output reg [1:0] active_profile,
    input wire [15:0] io_base,
    input wire aen,ior_n,iow_n,dack_n,
    input wire [19:0] address,
    input wire [7:0] write_data,
    output wire [7:0] bus_data,
    output wire bus_drive,iochrdy,opl_error,
    output wire io_selected,
    output wire dma_req,irq,
    input wire [7:0] adc_sample,
    input wire midi_rx,
    output wire midi_tx,
    output wire [7:0] dac_raw,
    output wire mailbox_overrun,
    output wire [15:0] rom_addr,
    output wire rom_bank,oscillator_enable,
    input wire [7:0] rom_data,
    input wire cms_enabled,gameport_enabled,
    input wire [3:0] buttons_n,axis_connected,
    input wire [95:0] axis_ticks,
    output wire opl_read,opl_write,opl_a0,
    output wire [1:0] cms_write,
    output wire cms_a0,
    output wire [7:0] sound_wdata,
    input wire [1:0] opl_volume,
    output wire opl_pcm_valid,
    output wire signed [15:0] opl_pcm,
    input wire signed [15:0] cms0_left,cms0_right,cms1_left,cms1_right,aux_pcm,
    output wire signed [15:0] audio_left,audio_right,
    output wire audio_valid,audio_clipped,
    output wire legacy_unsupported,legacy_underrun
);
    wire opl_req_valid,opl_req_write,opl_req_ready,opl_rsp_valid,opl_rsp_error;
    wire [19:0] opl_req_addr;
    wire [7:0] opl_req_data,opl_rsp_data;
    wire next_valid;
    reg sample_enable;
    // Consume the held sample one edge after the external block registers it.
    always @(posedge clk)if(!reset_n)sample_enable<=0;else sample_enable<=opl_pcm_valid;
    sb_card_opl_isa #(.CLOCK_HZ(CLOCK_HZ),.INTERNAL_CMS(INTERNAL_CMS)) card(.*);
    cpu_pcs86_adlib_byte #(.CLOCK_HZ(CLOCK_HZ)) opl(
        .clk(clk),.reset_n(reset_n),.enabled(active_profile!=3),.volume(opl_volume),
        .req_valid(opl_req_valid),.req_io(1'b1),.req_write(opl_req_write),.req_inta(1'b0),
        .req_addr(opl_req_addr),.req_data(opl_req_data),.req_ready(opl_req_ready),
        .rsp_valid(opl_rsp_valid),.rsp_error(opl_rsp_error),.rsp_data(opl_rsp_data),
        .next_valid(next_valid),.next_ready(1'b1),.next_rsp(1'b0),.next_error(1'b0),.next_data(8'hff),
        .pcm(opl_pcm),.pcm_valid(opl_pcm_valid));
endmodule
