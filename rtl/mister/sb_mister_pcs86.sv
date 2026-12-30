// SPDX-License-Identifier: GPL-3.0-or-later
// Experimental PCS86 integration. One JT8051, one existing OPL2, optional CMS.
// HPS/byte fabric/speaker stay on the service clock; card stays on CLK_50M.
module sb_mister_pcs86 #(parameter integer INTEL_RAM=1,INTERNAL_CMS=1,COMPACT_PCM=1,ECONOMY=1)(
    input wire service_clk,sound_clk,power_reset_n,machine_reset_n,
    input wire [1:0] requested_card,card_volume,speaker_volume,
    input wire requested_bank,requested_cms,requested_gameport,
    input wire ioctl_download,ioctl_wr,
    input wire [15:0] ioctl_index,
    input wire [26:0] ioctl_addr,
    input wire [7:0] ioctl_dout,
    output wire ioctl_wait,firmware_hold,
    input wire req_valid,req_io,req_write,req_inta,
    input wire [19:0] req_addr,
    input wire [7:0] req_data,
    output wire req_ready,rsp_valid,rsp_error,
    output wire [7:0] rsp_data,
    output wire next_valid,
    input wire next_ready,next_rsp,next_error,
    input wire [7:0] next_data,
    input wire device_valid,device_write,
    input wire [7:0] device_data,
    output wire device_ready,
    output wire [7:0] device_rdata,
    output wire dma_req,irq,
    input wire speaker_bit,
    output wire signed [15:0] audio_left,audio_right,
    output wire fault,
    output wire [1:0] bank_valid_service
);
    (* ASYNC_REG="TRUE", altera_attribute="-name SYNCHRONIZER_IDENTIFICATION FORCED_IF_ASYNCHRONOUS" *)
    reg [1:0] power_sync=0;
    // Leave a cold-reset window after loader initialization, including power-on.
    (* ASYNC_REG="TRUE", altera_attribute="-name SYNCHRONIZER_IDENTIFICATION FORCED_IF_ASYNCHRONOUS" *)
    reg [3:0] bus_sync=0;
    always @(posedge sound_clk or negedge power_reset_n)
        if(!power_reset_n)power_sync<=0;else power_sync<={power_sync[0],1'b1};
    always @(posedge sound_clk or negedge machine_reset_n)
        if(!machine_reset_n)bus_sync<=0;else bus_sync<={bus_sync[2:0],1'b1};
    wire sound_power_n=power_sync[1],sound_bus_n=bus_sync[3];
    reg [4:0] boot_configuration=0;
    always @(posedge service_clk)if(!machine_reset_n)
        boot_configuration<={requested_card,requested_bank,requested_cms && (INTERNAL_CMS!=0),requested_gameport};
    (* ASYNC_REG="TRUE", altera_attribute="-name SYNCHRONIZER_IDENTIFICATION FORCED_IF_ASYNCHRONOUS" *)
    reg [4:0] configuration_meta=0,configuration_sync=0;
    always @(posedge sound_clk)begin configuration_meta<=boot_configuration;configuration_sync<=configuration_meta;end
    wire cmd_s_valid,cmd_s_ready,cmd_s_response,cmd_d_valid,cmd_d_ready;
    wire [26:0] cmd_s_data,cmd_d_data;
    wire [8:0] cmd_s_result,cmd_d_result;
    sb_pcs86_bus bus(.clk(service_clk),.reset_n(machine_reset_n),
        .req_valid(req_valid),.req_io(req_io),.req_write(req_write),.req_inta(req_inta),.req_addr(req_addr),.req_data(req_data),
        .req_ready(req_ready),.rsp_valid(rsp_valid),.rsp_error(rsp_error),.rsp_data(rsp_data),
        .next_valid(next_valid),.next_ready(next_ready),.next_rsp(next_rsp),.next_error(next_error),.next_data(next_data),
        .device_valid(device_valid),.device_write(device_write),.device_data(device_data),.device_ready(device_ready),.device_rdata(device_rdata),
        .command_valid(cmd_s_valid),.command_ready(cmd_s_ready),.command_data(cmd_s_data),.response_valid(cmd_s_response),.response_data(cmd_s_result));
    sb_cdc_request commands(.src_clk(service_clk),.src_reset_n(machine_reset_n),.dst_clk(sound_clk),.dst_reset_n(sound_bus_n),
        .src_valid(cmd_s_valid),.src_ready(cmd_s_ready),.src_data(cmd_s_data),.src_response_valid(cmd_s_response),.src_response(cmd_s_result),
        .dst_valid(cmd_d_valid),.dst_ready(cmd_d_ready),.dst_data(cmd_d_data),.dst_response(cmd_d_result));
    wire fw_s_valid,fw_s_ready,fw_s_response,fw_d_valid,fw_d_ready,download_fault;
    wire [23:0] fw_s_data,fw_d_data;
    wire [1:0] fw_s_result,fw_d_result;
    sb_mister_ioctl loader(.clk(service_clk),.reset_n(power_reset_n),.ioctl_download(ioctl_download),.ioctl_wr(ioctl_wr),
        .ioctl_index(ioctl_index),.ioctl_addr(ioctl_addr),.ioctl_dout(ioctl_dout),.ioctl_wait(ioctl_wait),.machine_hold(firmware_hold),.fault(download_fault),
        .command_valid(fw_s_valid),.command_ready(fw_s_ready),.command_data(fw_s_data),.response_valid(fw_s_response),.response_data(fw_s_result));
    sb_cdc_request #(.REQUEST_BITS(24),.RESPONSE_BITS(2)) firmware_commands(
        .src_clk(service_clk),.src_reset_n(power_reset_n),.dst_clk(sound_clk),.dst_reset_n(sound_power_n),
        .src_valid(fw_s_valid),.src_ready(fw_s_ready),.src_data(fw_s_data),.src_response_valid(fw_s_response),.src_response(fw_s_result),
        .dst_valid(fw_d_valid),.dst_ready(fw_d_ready),.dst_data(fw_d_data),.dst_response(fw_d_result));
    reg firmware_response=0;
    always @(posedge sound_clk or negedge sound_power_n)
        if(!sound_power_n)firmware_response<=0;
        else if(fw_d_valid && !firmware_response)firmware_response<=1;
        else if(fw_d_valid && fw_d_ready)firmware_response<=0;
    assign fw_d_ready=firmware_response;
    wire load_fire=fw_d_valid && !firmware_response;
    wire load_bank=fw_d_data[21];
    wire [1:0] bank_valid,active_card;
    wire store_error,store_busy;
    assign fw_d_result={store_error,bank_valid[load_bank]};
    wire [15:0] io_addr;
    wire [7:0] io_wdata,io_rdata,dma_data,dma_rdata,opl_rdata,sound_wdata;
    wire io_read,io_write,dma_ack,dma_from_device,card_dma,card_irq;
    wire opl_read,opl_write,opl_a0,cms_a0;
    wire [1:0] cms_write;
    wire opl_req_valid,opl_req_write,opl_req_ready,opl_rsp_valid,opl_rsp_error,endpoint_fault;
    wire [19:0] opl_req_addr;
    wire [7:0] opl_req_data,opl_rsp_data;
    sb_mister_endpoint endpoint(.clk(sound_clk),.reset_n(sound_bus_n),
        .command_valid(cmd_d_valid),.command_data(cmd_d_data),.command_ready(cmd_d_ready),.response_data(cmd_d_result),
        .io_addr(io_addr),.io_read(io_read),.io_write(io_write),.io_wdata(io_wdata),.io_rdata(io_rdata),
        .dma_req(card_dma),.dma_ack(dma_ack),.dma_from_device(dma_from_device),.dma_data(dma_data),.dma_rdata(dma_rdata),
        .opl_read(opl_read),.opl_write(opl_write),.opl_a0(opl_a0),.opl_wdata(sound_wdata),.opl_rdata(opl_rdata),.opl_enabled(active_card!=0),
        .opl_req_valid(opl_req_valid),.opl_req_write(opl_req_write),.opl_req_addr(opl_req_addr),.opl_req_data(opl_req_data),
        .opl_req_ready(opl_req_ready),.opl_rsp_valid(opl_rsp_valid),.opl_rsp_error(opl_rsp_error),.opl_rsp_data(opl_rsp_data),.fault(endpoint_fault));
    wire signed [15:0] opl_pcm;
    cpu_pcs86_adlib_byte #(.CLOCK_HZ(50000000)) opl(
        .clk(sound_clk),.reset_n(sound_bus_n),.enabled(active_card!=0),.volume(2'd0),
        .req_valid(opl_req_valid),.req_io(1'b1),.req_write(opl_req_write),.req_inta(1'b0),
        .req_addr(opl_req_addr),.req_data(opl_req_data),.req_ready(opl_req_ready),.rsp_valid(opl_rsp_valid),
        .rsp_error(opl_rsp_error),.rsp_data(opl_rsp_data),.next_valid(),.next_ready(1'b1),.next_rsp(1'b0),.next_error(1'b0),.next_data(8'hff),
        .pcm(opl_pcm),.pcm_valid());
    wire signed [15:0] c0l,c0r,c1l,c1r;
    reg active_cms=0;
    always @(posedge sound_clk)if(!sound_power_n)active_cms<=0;
        else if(!sound_bus_n)active_cms<=configuration_sync[1];
    generate if(INTERNAL_CMS!=0)begin:cms
        sb_cms_pair pair(.clk(sound_clk),.reset_n(sound_bus_n),.enabled(active_card==2 && active_cms),
            .write_strobe(cms_write),.a0(cms_a0),.data(sound_wdata),
            .chip0_left(c0l),.chip0_right(c0r),.chip1_left(c1l),.chip1_right(c1r),.clock_enable());
    end else begin:no_cms
        assign c0l=0;assign c0r=0;assign c1l=0;assign c1r=0;
    end endgenerate
    wire signed [31:0] cms_left,cms_right,opl_volts=$signed(opl_pcm)*32'sd8192;
    sb_cms_scale scale_l(.codes({1'b0,c0l[13:6]}+{1'b0,c1l[13:6]}),.volts(cms_left));
    sb_cms_scale scale_r(.codes({1'b0,c0r[13:6]}+{1'b0,c1r[13:6]}),.volts(cms_right));
    // Imported from the qualified PCS86 compact-PCM integration (49ba3189).
    // OSD 0/1/2/3 = full/half/quarter/mute; card PCM uses the inverse order.
    (* ASYNC_REG="TRUE", altera_attribute="-name SYNCHRONIZER_IDENTIFICATION FORCED_IF_ASYNCHRONOUS" *)
    reg [1:0] volume_meta=3,volume_sync=3;
    always @(posedge sound_clk)begin
        if(!sound_power_n)begin volume_meta<=3;volume_sync<=3;end
        else begin volume_meta<=card_volume;volume_sync<=volume_meta;end
    end
    wire card_audio_valid,card_audio_fault,mailbox_fault;
    wire signed [15:0] card_left,card_right;
    sb_card_production #(.INTEL_RAM(INTEL_RAM),.COMPACT_PCM(COMPACT_PCM),.ECONOMY(ECONOMY)) card(
        .clk(sound_clk),.reset_n(sound_power_n),.cold_reset(!sound_bus_n),
        .requested_card(configuration_sync[4:3]),.requested_bank(configuration_sync[2]),
        .cms_enabled(configuration_sync[1]),.gameport_enabled(configuration_sync[0]),.active_card(active_card),.active_bank(),.configuration_pending(),
        .load_start(load_fire && fw_d_data[23:22]==0),.load_bank(load_bank),.load_write(load_fire && fw_d_data[23:22]==1),
        .load_finish(load_fire && fw_d_data[23:22]==2),.load_abort(load_fire && fw_d_data[23:22]==3),
        .load_addr(fw_d_data[20:8]),.load_data(fw_d_data[7:0]),.load_expected_crc32(load_bank?32'h82ca456b:32'h001ad348),
        .busy(store_busy),.load_error(store_error),.bank_valid(bank_valid),.bytes_loaded(),
        .io_base(16'h220),.io_addr(io_addr),.io_read(io_read),.io_write(io_write),.io_wdata(io_wdata),.io_selected(),.io_rdata(io_rdata),
        .dma_req(card_dma),.irq(card_irq),.dma_ack(dma_ack),.dma_from_device(dma_from_device),.dma_data(dma_data),.dma_rdata(dma_rdata),
        .adc_sample(8'h80),.midi_rx(1'b1),.midi_tx(),.dac_raw(),.dac_mute(),.mailbox_overrun(mailbox_fault),
        .buttons_n(4'hf),.axis_connected(4'd0),.axis_ticks(96'd0),
        .opl_read(opl_read),.opl_write(opl_write),.opl_a0(opl_a0),.opl_rdata(opl_rdata),
        .cms_write(cms_write),.cms_a0(cms_a0),.sound_wdata(sound_wdata),
        .opl_volts(opl_volts),.cms_left_volts(cms_left),.cms_right_volts(cms_right),
        .volume_setting(COMPACT_PCM!=0 ? 2'd3-volume_sync : 2'd3),
        .audio_valid(card_audio_valid),.audio_clipped(),.audio_fault(card_audio_fault),.intermediate_clip(),
        .audio_left(card_left),.audio_right(card_right),.audio_frame(),.audio_source_tag());
    wire sample_ready,sample_valid;
    wire [31:0] sample_data;
    reg sample_overrun=0;
    always @(posedge sound_clk)if(!sound_bus_n)sample_overrun<=0;
        else if(card_audio_valid && !sample_ready)sample_overrun<=1;
    sb_cdc_request #(.REQUEST_BITS(32),.RESPONSE_BITS(1)) samples(
        .src_clk(sound_clk),.src_reset_n(sound_bus_n),.dst_clk(service_clk),.dst_reset_n(machine_reset_n),
        .src_valid(card_audio_valid),.src_ready(sample_ready),.src_data({card_left,card_right}),.src_response_valid(),.src_response(),
        .dst_valid(sample_valid),.dst_ready(1'b1),.dst_data(sample_data),.dst_response(1'b0));
    reg signed [15:0] held_left=0,held_right=0;
    (* ASYNC_REG="TRUE", altera_attribute="-name SYNCHRONIZER_IDENTIFICATION FORCED_IF_ASYNCHRONOUS" *)
    reg [1:0] irq_sync=0,dma_sync=0,fault_sync=0;
    (* ASYNC_REG="TRUE", altera_attribute="-name SYNCHRONIZER_IDENTIFICATION FORCED_IF_ASYNCHRONOUS" *)
    reg [1:0] banks_meta=0,banks_sync=0;
    wire sound_fault=card_audio_fault || mailbox_fault || sample_overrun || endpoint_fault;
    always @(posedge service_clk or negedge machine_reset_n)begin
        if(!machine_reset_n)begin held_left<=0;held_right<=0;irq_sync<=0;dma_sync<=0;fault_sync<=0;end
        else begin
            irq_sync<={irq_sync[0],card_irq};dma_sync<={dma_sync[0],card_dma};fault_sync<={fault_sync[0],sound_fault};
            if(sample_valid)begin held_left<=sample_data[31:16];held_right<=sample_data[15:0];end
        end
    end
    always @(posedge service_clk)begin banks_meta<=bank_valid;banks_sync<=banks_meta;end
    assign irq=irq_sync[1];assign dma_req=dma_sync[1];assign bank_valid_service=banks_sync;
    assign fault=download_fault || fault_sync[1];
    wire signed [15:0] speaker_pcm;
    pcs86_audio_mix speaker(.clk(service_clk),.reset_n(machine_reset_n),.speaker_bit(speaker_bit),
        .speaker_volume(speaker_volume),.adlib_pcm(16'sd0),.pcm(speaker_pcm));
    // Compact PCM has already applied volume BEFORE clipping. Never attenuate
    // it a second time here. The alternative preserves the old reference path.
    wire signed [15:0] gain_left=COMPACT_PCM!=0 ? held_left : card_volume==3?16'sd0:(held_left>>>card_volume);
    wire signed [15:0] gain_right=COMPACT_PCM!=0 ? held_right : card_volume==3?16'sd0:(held_right>>>card_volume);
    wire signed [16:0] mixed_left={gain_left[15],gain_left}+{speaker_pcm[15],speaker_pcm};
    wire signed [16:0] mixed_right={gain_right[15],gain_right}+{speaker_pcm[15],speaker_pcm};
    function automatic signed [15:0] saturate(input signed [16:0] value);
        return value>17'sd32767 ? 16'sh7fff : value< -17'sd32768 ? 16'sh8000 : value[15:0];
    endfunction
    assign audio_left=machine_reset_n?saturate(mixed_left):16'sd0;
    assign audio_right=machine_reset_n?saturate(mixed_right):16'sd0;
endmodule
