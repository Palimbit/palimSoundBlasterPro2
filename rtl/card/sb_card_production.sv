// SPDX-License-Identifier: GPL-3.0-or-later
// Production peripheral composition: one JT8051, host-loaded ROM, one audio path.
// OPL/CMS synthesizers, XT DMA/PIC, PC speaker and platform mixer stay external.
module sb_card_production #(
    parameter integer CLOCK_HZ=50000000,ECONOMY=1,COMPACT_PCM=0,GRID_HZ=384000,PCM_HZ=48000,
    parameter integer BANKS=2,INTEL_RAM=1,
    parameter DEVICE_FAMILY="Cyclone V"
)(
    input wire clk,reset_n,cold_reset,
    // 0 None, 1 AdLib, 2 Snark Barker; 3 reserved and treated as None.
    input wire [1:0] requested_card,
    input wire requested_bank,cms_enabled,gameport_enabled,
    output reg [1:0] active_card,
    output wire active_bank,configuration_pending,
    input wire load_start,load_bank,load_write,load_finish,load_abort,
    input wire [12:0] load_addr,
    input wire [7:0] load_data,
    input wire [31:0] load_expected_crc32,
    output wire busy,load_error,
    output wire [1:0] bank_valid,
    output wire [12:0] bytes_loaded,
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
    output wire dac_mute,mailbox_overrun,
    input wire [3:0] buttons_n,axis_connected,
    input wire [95:0] axis_ticks,
    output wire opl_read,opl_write,opl_a0,
    input wire [7:0] opl_rdata,
    output wire [1:0] cms_write,
    output wire cms_a0,
    output wire [7:0] sound_wdata,
    input wire signed [31:0] opl_volts,cms_left_volts,cms_right_volts,
    input wire [1:0] volume_setting,
    output wire audio_valid,audio_clipped,audio_fault,intermediate_clip,
    output wire signed [15:0] audio_left,audio_right,
    output wire [31:0] audio_frame,audio_source_tag
);
    localparam [1:0] NONE=0,ADLIB=1,SNARK=2;
    reg active_cms,active_gameport;
    always @(posedge clk)begin
        if(!reset_n)begin active_card<=NONE;active_cms<=0;active_gameport<=0;end
        else if(cold_reset)begin
            active_card<=requested_card==SNARK?SNARK:requested_card==ADLIB?ADLIB:NONE;
            active_cms<=cms_enabled;active_gameport<=gameport_enabled;
        end
    end
    wire firmware_pending,store_reset;
    assign configuration_pending=firmware_pending || requested_card!=active_card ||
        cms_enabled!=active_cms || gameport_enabled!=active_gameport;
    wire card_on=reset_n && !cold_reset && active_card!=NONE;
    wire sb_on=card_on && active_card==SNARK;
    wire [15:0] rom_addr;
    wire [7:0] rom_data;
    wire oscillator_enable;
    sb_firmware_store #(.BANKS(BANKS),.INTEL_RAM(INTEL_RAM),.DEVICE_FAMILY(DEVICE_FAMILY)) firmware(
        .clk(clk),.reset_n(reset_n),.cold_reset(cold_reset),.requested_bank(requested_bank),
        .active_bank(active_bank),.profile_pending(firmware_pending),
        .load_start(load_start),.load_bank(load_bank),.load_write(load_write),
        .load_finish(load_finish),.load_abort(load_abort),.load_addr(load_addr),
        .load_data(load_data),.load_expected_crc32(load_expected_crc32),
        .busy(busy),.load_error(load_error),.bank_valid(bank_valid),.bytes_loaded(bytes_loaded),
        .mcu_reset(store_reset),.rom_enable(oscillator_enable),.rom_addr(rom_addr[11:0]),.rom_data(rom_data));
    wire mcu_selected,mcu_irq,mcu_dma,mcu_midi;
    wire [7:0] mcu_data,mcu_dma_data;
    // A DSP port reset is handled inside the bridge, never routed to cold_reset.
    sb_card_mcu #(.CLOCK_HZ(CLOCK_HZ)) mcu(
        .clk(clk),.reset_n(!store_reset && sb_on),.enabled(sb_on),
        .io_base(io_base),.io_addr(io_addr),.io_read(io_read),.io_write(io_write),.io_wdata(io_wdata),
        .io_selected(mcu_selected),.io_rdata(mcu_data),.dma_req(mcu_dma),
        .dma_ack(dma_ack && sb_on),.dma_data(dma_data),.dma_from_device(dma_from_device),
        .dma_rdata(mcu_dma_data),.irq(mcu_irq),.pcm(),.pcm_valid(),
        .mailbox_overrun(mailbox_overrun),.adc_sample(adc_sample),.midi_rx(midi_rx),
        .midi_tx(mcu_midi),.rom_addr(rom_addr),.rom_data(rom_data),.dac_raw(dac_raw),
        .oscillator_enable(oscillator_enable),.dac_mute(dac_mute));
    assign dma_req=sb_on && mcu_dma;
    assign dma_rdata=sb_on?mcu_dma_data:8'hff;
    assign irq=sb_on && mcu_irq;
    assign midi_tx=sb_on?mcu_midi:1'b1;
    wire opl_selected=card_on && (io_addr==16'h388 || io_addr==16'h389 ||
        (sb_on && (io_addr==io_base+16'h8 || io_addr==io_base+16'h9)));
    wire cms0=sb_on && active_cms && (io_addr==io_base || io_addr==io_base+1);
    wire cms1=sb_on && active_cms && (io_addr==io_base+2 || io_addr==io_base+3);
    wire game_selected=sb_on && active_gameport && io_addr[15:3]==13'h040;
    wire wr=reset_n && !cold_reset && io_write && !io_read;
    wire rd=reset_n && !cold_reset && io_read && !io_write;
    assign opl_read=opl_selected && rd && !io_addr[0];
    assign opl_write=opl_selected && wr;
    assign opl_a0=io_addr[0];assign cms_a0=io_addr[0];assign sound_wdata=io_wdata;
    assign cms_write={cms1 && wr,cms0 && wr};
    wire [7:0] game_data;
    sb_gameport gameport(.clk(clk),.reset_n(reset_n && !cold_reset),
        .enabled(sb_on && active_gameport),.trigger(game_selected && wr),
        .buttons_n(buttons_n),.axis_connected(axis_connected),.axis_ticks(axis_ticks),.data(game_data));
    assign io_selected=(sb_on && mcu_selected) || opl_selected || cms0 || cms1 || game_selected;
    assign io_rdata=sb_on && mcu_selected?mcu_data:
        opl_selected && !io_addr[0]?opl_rdata:game_selected?game_data:8'hff;
    wire [7:0] audio_dac=sb_on && !store_reset?dac_raw:8'd0;
    wire audio_mute=!sb_on || store_reset || dac_mute;
    wire signed [31:0] cms_l=sb_on && active_cms?cms_left_volts:32'sd0;
    wire signed [31:0] cms_r=sb_on && active_cms?cms_right_volts:32'sd0;
    // Compact PCM is a platform-neutral digital output option. Source filters
    // and antialias FIR remain; only the passive final network is replaced.
    generate if(COMPACT_PCM!=0)begin:compact
        sb_audio_pcm #(.CLOCK_HZ(CLOCK_HZ),.GRID_HZ(GRID_HZ),.PCM_HZ(PCM_HZ)) audio(
            .clk(clk),.reset_n(reset_n && !cold_reset),.enabled(card_on),.dac_code(audio_dac),.mute(audio_mute),
            .opl_volts(opl_volts),.cms_left_volts(cms_l),.cms_right_volts(cms_r),.volume_setting(volume_setting),
            .valid(audio_valid),.pcm_clipped(audio_clipped),.fault(audio_fault),.intermediate_clip(intermediate_clip),
            .pcm_left(audio_left),.pcm_right(audio_right),.pcm_frame(audio_frame),.pcm_source_tag(audio_source_tag));
    end else if(ECONOMY!=0)begin:economical
        sb_audio_economy #(.CLOCK_HZ(CLOCK_HZ),.GRID_HZ(GRID_HZ),.PCM_HZ(PCM_HZ)) audio(
            .clk(clk),.reset_n(reset_n && !cold_reset),.enabled(card_on),.dac_code(audio_dac),.mute(audio_mute),
            .opl_volts(opl_volts),.cms_left_volts(cms_l),.cms_right_volts(cms_r),.volume_setting(volume_setting),
            .valid(audio_valid),.pcm_clipped(audio_clipped),.fault(audio_fault),.intermediate_clip(intermediate_clip),
            .pcm_left(audio_left),.pcm_right(audio_right),.pcm_frame(audio_frame),.pcm_source_tag(audio_source_tag));
    end else begin:detailed
        sb_audio_chain #(.CLOCK_HZ(CLOCK_HZ),.GRID_HZ(GRID_HZ),.PCM_HZ(PCM_HZ)) audio(
            .clk(clk),.reset_n(reset_n && !cold_reset),.enabled(card_on),.dac_code(audio_dac),.mute(audio_mute),
            .opl_volts(opl_volts),.cms_left_volts(cms_l),.cms_right_volts(cms_r),.volume_setting(volume_setting),
            .valid(audio_valid),.pcm_clipped(audio_clipped),.fault(audio_fault),.intermediate_clip(intermediate_clip),
            .pcm_left(audio_left),.pcm_right(audio_right),.pcm_frame(audio_frame),.pcm_source_tag(audio_source_tag));
    end endgenerate
endmodule
