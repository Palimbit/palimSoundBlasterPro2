// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (c) 2026 rtzor (Palimbit).
// Sound Blaster Pro 2 (CT1600), small build: the DSP is its 8051 program on
// palim_mcs51 (palimPCPeripherals) behind the card's mailbox, with the port
// wiring of docs/pro2/dsp-302-pins.md; the mixer register file, the stereo
// switch and the FM adapter are those of sb_pro2_card. The FM is one YM3812
// (OPL2) where the CT1600 has a YMF262 (OPL3): docs/pro2/opl2.md.
//
//  - The DSP program is 4,096 bytes written by the host through program_*
//    while program_valid is low; the microcontroller is held in reset until
//    program_valid. No program is contained in this source.
//  - The microcontroller's machine cycle is 1 MHz (a 12 MHz crystal) as an
//    enable of clk. Its internal RAM keeps its contents through reset.
//  - A pin of P1 or P2 is the port latch ANDed with what the card drives;
//    P1 reads adc_sample while P2.4 is low. One strobe goes to the mailbox
//    when RD or WR of a MOVX rises, and the byte read is held for the chip.
//  - voice_* and fm_* are the two sources of each channel after their own
//    mixer level and the master level (sb_pro2_levels), not yet summed.
//
// Not on this card: the joystick port, the CD-ROM interface, the CD, line
// and microphone inputs (their mixer registers are stored and read back),
// the output and input filters.
module sb_pro2_compact_card #(
    parameter integer CLOCK_HZ=48000000,
    // COMPACT of the FM chip (sb_pro_opl2).
    parameter integer OPL_COMPACT=0,
    // 1: the first stereo byte after a switch restart goes left (Creative).
    parameter bit STEREO_FIRST_LEFT=1
)(
    input wire clk,reset_n,
    input wire program_write,
    input wire [11:0] program_addr,
    input wire [7:0] program_data,
    input wire program_valid,
    // One clk cycle of io_read or io_write is one access; io_rdata is the
    // byte of the port at io_addr in that cycle.
    input wire [15:0] io_base,io_addr,
    input wire io_read,io_write,
    input wire [7:0] io_wdata,
    output wire io_selected,
    output wire [7:0] io_rdata,
    output wire dma_req,irq,
    input wire dma_ack,dma_from_device,
    input wire [7:0] dma_data,adc_sample,
    output wire [7:0] dma_rdata,
    input wire midi_rx,
    output wire midi_tx,
    output wire mailbox_overrun,
    output wire stereo,
    output wire [7:0] dac_left,dac_right,
    output wire signed [15:0] voice_left,voice_right,fm_left,fm_right
);
    initial if(CLOCK_HZ<36000000)$error("palim_mcs51 needs 36 clocks or more to the machine cycle");
    wire card_on=reset_n && program_valid;
    // ---- DSP program memory: one port, the host's before program_valid.
    wire [15:0] rom_addr;
    (* ramstyle="M9K, no_rw_check" *) reg [7:0] store[0:4095];
    reg [7:0] rom_data;
    wire [11:0] program_at=program_valid ? rom_addr[11:0] : program_addr;
    always @(posedge clk)begin
        if(program_write && !program_valid)store[program_at]<=program_data;
        rom_data<=store[program_at];
    end
    // ---- DSP.
    wire mcu_reset,dsp_selected,movx_read,movx_write,bus_rd,bus_wr;
    wire [7:0] dsp_data,p0,p1,p2,p3_o,p2_card,movx_wdata,to_dsp;
    wire [7:0] p3=p3_o | 8'hc0;
    localparam integer PW=$clog2(CLOCK_HZ);
    reg [PW-1:0] phase=0;
    wire mc_en=!mcu_reset && phase>=CLOCK_HZ-1000000;
    always @(posedge clk)begin
        if(mcu_reset)phase<=0;
        else if(mc_en)phase<=phase+PW'(1000000)-PW'(CLOCK_HZ);
        else phase<=phase+PW'(1000000);
    end
    reg rd_q=0,wr_q=0;
    reg [7:0] read_q=0;
    always @(posedge clk)begin
        rd_q<=bus_rd;wr_q<=bus_wr;
        if(movx_read)read_q<=to_dsp;
    end
    assign movx_read=bus_rd && !rd_q;
    assign movx_write=bus_wr && !wr_q;
    wire [7:0] p1_card=!p2[4] ? adc_sample : 8'hff;
    sb_card_bridge bridge(
        .clk(clk),.reset_n(card_on),.enabled(1'b1),.io_base(io_base),.io_addr(io_addr),
        .io_read(io_read),.io_write(io_write),.io_wdata(io_wdata),
        .io_selected(dsp_selected),.io_rdata(dsp_data),.mcu_reset(mcu_reset),
        .p1_out(p1),.p2_out(p2),.p3_out(p3),.p2_in(p2_card),.mic_less_than_dac(1'b1),
        .movx_read(movx_read),.movx_write(movx_write),.movx_wdata(movx_wdata),.movx_rdata(to_dsp),
        .dma_req(dma_req),.dma_ack(dma_ack),.dma_data(dma_data),.dma_from_device(dma_from_device),
        .dma_rdata(dma_rdata),.irq(irq),.pcm(),.pcm_valid(),.mailbox_overrun(mailbox_overrun));
    /* verilator lint_off PINCONNECTEMPTY */
    palim_mcs51 dsp(
        .clk(clk),.reset(mcu_reset),.mc_en(mc_en),.rom_addr(rom_addr),.rom_data(rom_data),
        .p0_i(bus_rd ? (movx_read ? to_dsp : read_q) : p0),.p1_i(p1_card & p1),.p2_i(p2_card & p2),
        .p3_i({p3_o[7:1],p3_o[0] & midi_rx}),
        .p0_o(p0),.p1_o(p1),.p2_o(p2),.p3_o(p3_o),
        .bus_addr(),.bus_wdata(movx_wdata),.bus_rd(bus_rd),.bus_wr(bus_wr));
    /* verilator lint_on PINCONNECTEMPTY */
    assign midi_tx=p3_o[1];
    // ---- Mixer registers and the stereo switch.
    wire mixer_selected,mixer_reset,output_written;
    wire [7:0] mixer_data;
    wire [5:0] voice_volume,master_volume,fm_volume;
    sb_pro_mixer mixer(
        .clk(clk),.reset_n(reset_n),.enabled(1'b1),
        .io_base(io_base),.io_addr(io_addr),.io_read(io_read),.io_write(io_write),.io_wdata(io_wdata),
        .io_selected(mixer_selected),.io_rdata(mixer_data),
        .voice_volume(voice_volume),.master_volume(master_volume),.fm_volume(fm_volume),
        .cd_volume(),.line_volume(),.mic_volume(),.input_source(),.input_filter_high(),
        .input_filter_bypass(),.output_filter_bypass(),
        .stereo(stereo),.reset_pulse(mixer_reset),.output_write_pulse(output_written));
    sb_pro_stereo #(.CLOCK_HZ(CLOCK_HZ)) switch(
        .clk(clk),.reset_n(card_on),.stereo(stereo),
        .restart(mixer_reset || output_written),.first_left(STEREO_FIRST_LEFT),
        .dac_raw(p1),.sample_request(p3[5]),.byte_taken(movx_read),
        .left(dac_left),.right(dac_right),.right_selected());
    // ---- FM.
    wire fm_selected;
    wire [7:0] fm_data;
    wire signed [15:0] fm_pcm;
    sb_pro_opl2 #(.CLOCK_HZ(CLOCK_HZ),.COMPACT(OPL_COMPACT)) fm(
        .clk(clk),.reset_n(reset_n),.enabled(1'b1),
        .io_base(io_base),.io_addr(io_addr),.io_read(io_read),.io_write(io_write),.io_wdata(io_wdata),
        .io_selected(fm_selected),.io_rdata(fm_data),.pcm(fm_pcm),.pcm_valid());
    assign io_selected=dsp_selected || mixer_selected || fm_selected;
    assign io_rdata=dsp_selected ? dsp_data : mixer_selected ? mixer_data : fm_selected ? fm_data : 8'hff;
    sb_pro2_levels levels(
        .clk(clk),.voice_left(dac_left),.voice_right(dac_right),.voice_mute(p2[0] || !card_on),.fm(fm_pcm),
        .voice_volume(voice_volume),.fm_volume(fm_volume),.master_volume(master_volume),
        .voice_out_left(voice_left),.voice_out_right(voice_right),.fm_out_left(fm_left),.fm_out_right(fm_right));
endmodule
