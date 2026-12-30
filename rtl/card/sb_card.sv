// SPDX-License-Identifier: GPL-3.0-or-later
// Card development composition. OPL2 stays external; dual CMS is internal by default.
// No DSP ROM or independently licensed synthesizer is included here.
module sb_card #(parameter integer CLOCK_HZ=50000000,INTERNAL_CMS=1)(
    input wire clk,reset_n,
    input wire [1:0] requested_profile,
    output reg [1:0] active_profile,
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
    input wire [7:0] opl_rdata,
    input wire sample_enable,
    input wire signed [15:0] opl_pcm,cms0_left,cms0_right,cms1_left,cms1_right,aux_pcm,
    output wire signed [15:0] audio_left,audio_right,
    output wire audio_valid,audio_clipped,
    output wire legacy_unsupported,legacy_underrun
);
    localparam [1:0] CREATIVE=0,ANCHOR=1,LEGACY=2,DISABLED=3;
    always @(posedge clk)if(!reset_n)active_profile<=requested_profile;
    wire enabled=active_profile!=DISABLED;
    wire mcu_on=active_profile==CREATIVE || active_profile==ANCHOR;
    wire legacy_on=active_profile==LEGACY;
    assign rom_bank=active_profile==ANCHOR;
    wire mcu_selected,legacy_selected,mcu_dma,legacy_dma,mcu_irq,legacy_irq;
    wire [7:0] mcu_data,legacy_data;
    wire signed [15:0] mcu_pcm,legacy_pcm;
    wire mcu_valid,legacy_valid;
    wire mcu_midi;
    sb_card_mcu #(.CLOCK_HZ(CLOCK_HZ)) mcu(
        .clk(clk),.reset_n(reset_n),.enabled(mcu_on),.io_base(io_base),.io_addr(io_addr),
        .io_read(io_read),.io_write(io_write),.io_wdata(io_wdata),
        .io_selected(mcu_selected),.io_rdata(mcu_data),.dma_req(mcu_dma),
        .dma_ack(dma_ack && mcu_on),.dma_data(dma_data),.dma_from_device(dma_from_device),
        .dma_rdata(dma_rdata),.irq(mcu_irq),.pcm(mcu_pcm),.pcm_valid(mcu_valid),
        .mailbox_overrun(mailbox_overrun),.adc_sample(adc_sample),.midi_rx(midi_rx),
        .midi_tx(mcu_midi),.dac_raw(dac_raw),.rom_addr(rom_addr),.rom_data(rom_data),
        .oscillator_enable(oscillator_enable));
    sb_dsp #(.CLOCK_HZ(CLOCK_HZ)) legacy(
        .clk(clk),.reset_n(reset_n),.enabled(legacy_on),.io_base(io_base),.io_addr(io_addr),
        .io_read(io_read),.io_write(io_write),.io_wdata(io_wdata),
        .io_selected(legacy_selected),.io_rdata(legacy_data),.dma_req(legacy_dma),
        .dma_ack(dma_ack && legacy_on && !dma_from_device),.dma_data(dma_data),
        .irq(legacy_irq),.pcm(legacy_pcm),.pcm_valid(legacy_valid),
        .unsupported(legacy_unsupported),.underrun(legacy_underrun));
    assign dma_req=mcu_on?mcu_dma:legacy_on?legacy_dma:1'b0;
    assign irq=mcu_on?mcu_irq:legacy_on?legacy_irq:1'b0;
    assign midi_tx=mcu_on?mcu_midi:1'b1;
    wire opl_sel=enabled && (io_addr==16'h388 || io_addr==16'h389 ||
        io_addr==io_base+16'h8 || io_addr==io_base+16'h9);
    wire cms0_sel=enabled && cms_enabled && (io_addr==io_base || io_addr==io_base+1);
    wire cms1_sel=enabled && cms_enabled && (io_addr==io_base+2 || io_addr==io_base+3);
    // Three low address bits are not decoded by the reference gameport.
    wire game_sel=enabled && gameport_enabled && io_addr[15:3]==13'h040;
    wire wr=reset_n && io_write && !io_read;
    wire rd=reset_n && io_read && !io_write;
    assign opl_read=opl_sel && rd && !io_addr[0];
    assign opl_write=opl_sel && wr;
    assign opl_a0=io_addr[0];
    assign cms_a0=io_addr[0];
    assign cms_write={cms1_sel && wr,cms0_sel && wr};
    assign sound_wdata=io_wdata;
    wire [7:0] game_data;
    sb_gameport gameport(.clk(clk),.reset_n(reset_n),.enabled(enabled && gameport_enabled),
        .trigger(game_sel && wr),.buttons_n(buttons_n),.axis_connected(axis_connected),
        .axis_ticks(axis_ticks),.data(game_data));
    assign io_selected=mcu_selected || legacy_selected || opl_sel || cms0_sel || cms1_sel || game_sel;
    assign io_rdata=mcu_selected?mcu_data:legacy_selected?legacy_data:
        (opl_sel && !io_addr[0])?opl_rdata:game_sel?game_data:8'hff;
    wire signed [15:0] cms_l0,cms_r0,cms_l1,cms_r1;
    generate if(INTERNAL_CMS!=0)begin:cms
        sb_cms_pair #(.CLOCK_HZ(CLOCK_HZ)) pair(.clk(clk),.reset_n(reset_n),
            .enabled(enabled && cms_enabled),.write_strobe(cms_write),.a0(cms_a0),.data(sound_wdata),
            .chip0_left(cms_l0),.chip0_right(cms_r0),.chip1_left(cms_l1),.chip1_right(cms_r1),
            .clock_enable());
    end else begin:external_cms
        assign cms_l0=cms0_left;assign cms_r0=cms0_right;
        assign cms_l1=cms1_left;assign cms_r1=cms1_right;
    end endgenerate
    sb_card_audio audio(.clk(clk),.reset_n(reset_n),.enabled(enabled),.sample_enable(sample_enable),
        .dsp(mcu_on?mcu_pcm:legacy_on?legacy_pcm:16'sd0),.opl(opl_pcm),
        .cms0_left(cms_enabled?cms_l0:16'sd0),.cms0_right(cms_enabled?cms_r0:16'sd0),
        .cms1_left(cms_enabled?cms_l1:16'sd0),.cms1_right(cms_enabled?cms_r1:16'sd0),
        .aux(aux_pcm),.left(audio_left),.right(audio_right),.valid(audio_valid),.clipped(audio_clipped));
endmodule
