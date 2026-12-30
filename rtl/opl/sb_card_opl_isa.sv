// SPDX-License-Identifier: GPL-3.0-or-later
// Synchronous ISA card with a request/response link to an external OPL2 block.
module sb_card_opl_isa #(parameter integer CLOCK_HZ=50000000,INTERNAL_CMS=1)(
    input wire clk,reset_n,
    input wire [1:0] requested_profile,
    output reg [1:0] active_profile,
    input wire [15:0] io_base,
    input wire aen,ior_n,iow_n,dack_n,
    input wire [19:0] address,
    input wire [7:0] write_data,
    output wire [7:0] bus_data,
    output wire bus_drive,iochrdy,opl_error,
    output wire opl_req_valid,opl_req_write,
    output wire [19:0] opl_req_addr,
    output wire [7:0] opl_req_data,
    input wire opl_req_ready,opl_rsp_valid,opl_rsp_error,
    input wire [7:0] opl_rsp_data,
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
    input wire sample_enable,
    input wire signed [15:0] opl_pcm,cms0_left,cms0_right,cms1_left,cms1_right,aux_pcm,
    output wire signed [15:0] audio_left,audio_right,
    output wire audio_valid,audio_clipped,
    output wire legacy_unsupported,legacy_underrun
);
    wire [15:0] io_addr;
    wire io_read,io_write,dma_ack,dma_from_device;
    wire [7:0] io_wdata,io_rdata,dma_data,dma_rdata;
    sb_card #(.CLOCK_HZ(CLOCK_HZ),.INTERNAL_CMS(INTERNAL_CMS)) card(.*);
    wire [7:0] opl_rdata;
    wire opl_available,opl_done,cancel;
    wire reading=!ior_n && iow_n;
    wire writing=ior_n && !iow_n;
    wire opl_address=active_profile!=3 && (address[15:0]==16'h388 || address[15:0]==16'h389 ||
        address[15:0]==io_base+16'h8 || address[15:0]==io_base+16'h9);
    wire opl_access=opl_address && (writing || (reading && !address[0]));
    sb_opl_request_bridge bridge(.clk(clk),.reset_n(reset_n),.enabled(active_profile!=3),
        .start(opl_read || opl_write),.write(opl_write),.a0(opl_a0),.data(sound_wdata),.cancel(cancel),
        .available(opl_available),.done(opl_done),.result(opl_rdata),.error(opl_error),
        .req_valid(opl_req_valid),.req_write(opl_req_write),.req_addr(opl_req_addr),.req_data(opl_req_data),
        .req_ready(opl_req_ready),.rsp_valid(opl_rsp_valid),.rsp_error(opl_rsp_error),.rsp_data(opl_rsp_data));
    sb_isa_wait_adapter adapter(.clk(clk),.reset_n(reset_n),.enabled(1'b1),
        .aen(aen),.ior_n(ior_n),.iow_n(iow_n),.dack_n(dack_n),.address(address),
        .write_data(write_data),.selected(io_selected),.dma_req(dma_req),
        .read_data(io_rdata),.dma_read_data(dma_rdata),.io_addr(io_addr),
        .access_admit(!opl_access || opl_available),.access_ready(!opl_access || opl_done),.cancel(cancel),.iochrdy(iochrdy),
        .io_read(io_read),.io_write(io_write),.dma_ack(dma_ack),.dma_from_device(dma_from_device),
        .io_wdata(io_wdata),.dma_data(dma_data),.bus_data(bus_data),.bus_drive(bus_drive));
endmodule
