// SPDX-License-Identifier: GPL-3.0-or-later
// Sound Blaster Pro 2 (CT1600) peripheral composition: one JT8051 running a
// host-loaded DSP 3.02 image with the Pro 2 port wiring, the mixer register
// file, the stereo switch, FM, the gameport and a digital stereo mix. The FM
// is one YM3812 (OPL2) where the CT1600 has a YMF262 (OPL3): a temporary
// deviation recorded in docs/pro2/opl2.md.
// The host supplies the bus, DMA, interrupt controller and audio backend.
// What is behavioural or assumed is listed in docs/pro2/card.md.
module sb_pro2_card #(
    parameter integer CLOCK_HZ=50000000,PCM_HZ=48000,
    parameter integer BANKS=2,INTEL_RAM=1,
    // 1: the first stereo byte after a switch restart goes left (Creative).
    // 0: it goes right; kept for a future menu option.
    parameter bit STEREO_FIRST_LEFT=1,
    parameter DEVICE_FAMILY="Cyclone V"
)(
    input wire clk,reset_n,cold_reset,
    // Sampled at cold reset, like the image selection.
    input wire card_enabled,requested_bank,gameport_enabled,
    output reg active_card,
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
    output wire mailbox_overrun,
    input wire [3:0] buttons_n,axis_connected,
    input wire [95:0] axis_ticks,
    // CD audio from the host (16-bit stereo, two's complement), mixed at the
    // CD level of mixer register 28h.
    input wire signed [15:0] cd_left,cd_right,
    // Mixer state the host may need: recording source and filters are not
    // applied inside this card yet.
    output wire [1:0] input_source,mic_volume,
    output wire [5:0] cd_volume,line_volume,
    output wire input_filter_high,input_filter_bypass,output_filter_bypass,
    output wire stereo,record_stereo,adc_read_n,
    output wire audio_valid,audio_clipped,
    output wire signed [15:0] audio_left,audio_right
);
    reg active_gameport;
    always @(posedge clk)begin
        if(!reset_n)begin active_card<=0;active_gameport<=0;end
        else if(cold_reset)begin active_card<=card_enabled;active_gameport<=gameport_enabled;end
    end
    wire firmware_pending,store_reset;
    assign configuration_pending=firmware_pending || card_enabled!=active_card ||
        gameport_enabled!=active_gameport;
    wire run=reset_n && !cold_reset;
    wire card_on=run && active_card;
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
    wire dsp_selected,dsp_irq,dsp_dma,dsp_midi,dac_mute,sample_request,byte_taken;
    wire [7:0] dsp_data,dsp_dma_data,dac_raw;
    // A DSP port reset is handled inside the bridge, never routed to cold_reset.
    sb_card_mcu #(.CLOCK_HZ(CLOCK_HZ),.PRO2(1)) dsp(
        .clk(clk),.reset_n(!store_reset && card_on),.enabled(card_on),
        .io_base(io_base),.io_addr(io_addr),.io_read(io_read),.io_write(io_write),.io_wdata(io_wdata),
        .io_selected(dsp_selected),.io_rdata(dsp_data),.dma_req(dsp_dma),
        .dma_ack(dma_ack && card_on),.dma_data(dma_data),.dma_from_device(dma_from_device),
        .dma_rdata(dsp_dma_data),.irq(dsp_irq),.pcm(),.pcm_valid(),
        .mailbox_overrun(mailbox_overrun),.adc_sample(adc_sample),.midi_rx(midi_rx),
        .midi_tx(dsp_midi),.rom_addr(rom_addr),.rom_data(rom_data),.dac_raw(dac_raw),
        .oscillator_enable(oscillator_enable),.dac_mute(dac_mute),
        .adc_read_n(adc_read_n),.record_stereo(record_stereo),.aux_p22(),
        .sample_request(sample_request),.byte_taken(byte_taken));
    assign dma_req=card_on && dsp_dma;
    assign dma_rdata=card_on?dsp_dma_data:8'hff;
    assign irq=card_on && dsp_irq;
    assign midi_tx=card_on?dsp_midi:1'b1;
    wire mixer_selected,mixer_reset,output_written;
    wire [7:0] mixer_data;
    wire [5:0] voice_volume,master_volume,fm_volume;
    sb_pro_mixer mixer(
        .clk(clk),.reset_n(run),.enabled(card_on),
        .io_base(io_base),.io_addr(io_addr),.io_read(io_read),.io_write(io_write),.io_wdata(io_wdata),
        .io_selected(mixer_selected),.io_rdata(mixer_data),
        .voice_volume(voice_volume),.master_volume(master_volume),.fm_volume(fm_volume),
        .cd_volume(cd_volume),.line_volume(line_volume),.mic_volume(mic_volume),
        .input_source(input_source),.input_filter_high(input_filter_high),
        .input_filter_bypass(input_filter_bypass),.output_filter_bypass(output_filter_bypass),
        .stereo(stereo),.reset_pulse(mixer_reset),.output_write_pulse(output_written));
    wire [7:0] voice_left,voice_right;
    sb_pro_stereo #(.CLOCK_HZ(CLOCK_HZ)) switch(
        .clk(clk),.reset_n(card_on && !store_reset),.stereo(stereo),
        .restart(mixer_reset || output_written),.first_left(STEREO_FIRST_LEFT),
        .dac_raw(dac_raw),.sample_request(sample_request),.byte_taken(byte_taken),
        .left(voice_left),.right(voice_right),.right_selected());
    wire fm_selected;
    wire [7:0] fm_data;
    wire signed [15:0] fm_pcm;
    sb_pro_opl2 #(.CLOCK_HZ(CLOCK_HZ)) fm(
        .clk(clk),.reset_n(run),.enabled(card_on),
        .io_base(io_base),.io_addr(io_addr),.io_read(io_read),.io_write(io_write),.io_wdata(io_wdata),
        .io_selected(fm_selected),.io_rdata(fm_data),.pcm(fm_pcm),.pcm_valid());
    wire game_selected=card_on && active_gameport && io_addr[15:3]==13'h040;
    wire [7:0] game_data;
    sb_gameport gameport(.clk(clk),.reset_n(run),
        .enabled(card_on && active_gameport),.trigger(game_selected && io_write && !io_read),
        .buttons_n(buttons_n),.axis_connected(axis_connected),.axis_ticks(axis_ticks),.data(game_data));
    assign io_selected=dsp_selected || mixer_selected || fm_selected || game_selected;
    assign io_rdata=dsp_selected?dsp_data:mixer_selected?mixer_data:fm_selected?fm_data:
        game_selected?game_data:8'hff;
    sb_pro2_audio #(.CLOCK_HZ(CLOCK_HZ),.PCM_HZ(PCM_HZ)) audio(
        .clk(clk),.reset_n(run),.enabled(card_on),
        .voice_left(voice_left),.voice_right(voice_right),.voice_mute(dac_mute || store_reset),
        .fm_left(fm_pcm),.fm_right(fm_pcm),.cd_left(cd_left),.cd_right(cd_right),
        .voice_volume(voice_volume),.fm_volume(fm_volume),.cd_volume(cd_volume),.master_volume(master_volume),
        .valid(audio_valid),.audio_left(audio_left),.audio_right(audio_right),.clipped(audio_clipped));
endmodule
