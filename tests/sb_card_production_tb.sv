// SPDX-License-Identifier: GPL-3.0-or-later
`timescale 1ns/1ps
module sb_card_production_tb #(parameter integer BANKS=2,CLOCK_HZ=50000000,INTEL_RAM=0,ECONOMY=1,
    parameter DEVICE_FAMILY="Cyclone V");
    localparam realtime HALF_NS=500000000.0/CLOCK_HZ;
    reg clk=0;always #(HALF_NS)clk=~clk;
    reg reset_n=0,cold_reset=1,requested_bank=0;
    wire active_bank,profile_pending,busy,load_error,mcu_reset;
    wire [1:0] bank_valid;
    wire [12:0] bytes_loaded;
    reg load_start=0,load_bank=0,load_write=0,load_finish=0,load_abort=0;
    reg [12:0] load_addr=0;
    reg [7:0] load_data=0;
    reg [31:0] load_expected_crc32=0,crc0,crc1;
    wire [15:0] rom_addr;
    wire [7:0] rom_data;
    wire oscillator_enable;
    reg [7:0] creative[0:4095],anchor[0:4095],saved_ram[0:127];
    reg [15:0] io_addr=0;
    reg io_read=0,io_write=0;
    reg [7:0] io_wdata=0;
    wire [7:0] io_rdata,dac_raw;
    wire io_selected,dma_req,irq,pcm_valid,mailbox_overrun,midi_tx;
    wire signed [15:0] pcm;
    integer checks=0;
    reg [1:0] requested_card=2;
    wire [1:0] active_card;
    wire configuration_pending,audio_fault,audio_valid,opl_read,opl_write,opl_a0;
    wire [1:0] cms_write;
    reg cms_enabled=1,gameport_enabled=1,dma_ack=0,dma_from_device=0;
    reg [7:0] dma_data=0;
    wire [7:0] dma_rdata;
    assign mcu_reset=dut.store_reset || !dut.sb_on;
    assign oscillator_enable=dut.oscillator_enable;
    assign active_bank=dut.active_bank;
    assign profile_pending=dut.firmware_pending;
    sb_card_production #(.CLOCK_HZ(CLOCK_HZ),.BANKS(BANKS),.INTEL_RAM(INTEL_RAM),
        .ECONOMY(ECONOMY),.DEVICE_FAMILY(DEVICE_FAMILY)) dut(
        .clk(clk),.reset_n(reset_n),.cold_reset(cold_reset),.requested_card(requested_card),
        .requested_bank(requested_bank),.active_card(active_card),.active_bank(),
        .configuration_pending(configuration_pending),.cms_enabled(cms_enabled),.gameport_enabled(gameport_enabled),
        .load_start(load_start),.load_bank(load_bank),.load_write(load_write),.load_finish(load_finish),
        .load_abort(load_abort),.load_addr(load_addr),.load_data(load_data),.load_expected_crc32(load_expected_crc32),
        .busy(busy),.load_error(load_error),.bank_valid(bank_valid),.bytes_loaded(bytes_loaded),
        .io_base(16'h220),.io_addr(io_addr),.io_read(io_read),.io_write(io_write),.io_wdata(io_wdata),
        .io_selected(io_selected),.io_rdata(io_rdata),.dma_req(dma_req),.irq(irq),
        .dma_ack(dma_ack),.dma_from_device(dma_from_device),.dma_data(dma_data),.dma_rdata(dma_rdata),
        .adc_sample(8'h80),.midi_rx(1'b1),.midi_tx(midi_tx),.dac_raw(dac_raw),.dac_mute(),
        .mailbox_overrun(mailbox_overrun),.buttons_n(4'hf),.axis_connected(4'd0),.axis_ticks(96'd0),
        .opl_read(opl_read),.opl_write(opl_write),.opl_a0(opl_a0),.opl_rdata(8'hc6),
        .cms_write(cms_write),.cms_a0(),.sound_wdata(),
        .opl_volts(32'sd134217728),.cms_left_volts(32'sd0),.cms_right_volts(32'sd0),.volume_setting(2'd3),
        .audio_valid(audio_valid),.audio_clipped(),.audio_fault(audio_fault),.intermediate_clip(),
        .audio_left(),.audio_right(),.audio_frame(),.audio_source_tag());
    generate if(ECONOMY==0)begin:diagnose
        always @(negedge clk)if(reset_n && !cold_reset && audio_fault)
            $display("FAULT detail dsp=%b opl=%b cms=%b join=%b output=%b fir=%b time=%0t",dut.detailed.audio.de,dut.detailed.audio.oe,dut.detailed.audio.ce,dut.detailed.audio.sum_error,dut.detailed.audio.out_error,dut.detailed.audio.fir_overrun,$time);
    end endgenerate
    integer audio_frames=0;
    always @(negedge clk)if(reset_n && !cold_reset)begin
        if(audio_fault)$fatal(1,"production audio schedule");
        if(audio_valid)audio_frames++;
    end
    task automatic check(input bit condition,input string message);
        checks++;
        if(!condition)$fatal(1,"%s",message);
    endtask
    task automatic step(input integer count);
        repeat(count)begin @(posedge clk);#1;end
    endtask
    task automatic write_port(input integer offset,input byte data);
        @(negedge clk);io_addr=16'h220+16'(offset);io_wdata=data;io_write=1;
        step(1);@(negedge clk);io_write=0;
    endtask
    task automatic read_port(input integer offset,output byte data);
        @(negedge clk);io_addr=16'h220+16'(offset);io_read=1;#1;data=io_rdata;
        step(1);@(negedge clk);io_read=0;
    endtask
    task automatic send(input byte data);
        byte status;integer limit;limit=CLOCK_HZ/100;
        do begin read_port(12,status);limit--;end while(status[7] && limit>0);
        check(!status[7],"loaded MCU accepts command");write_port(12,data);
    endtask
    task automatic receive(input byte expected);
        byte status,data;integer limit;limit=CLOCK_HZ/100;
        do begin read_port(14,status);limit--;end while(!status[7] && limit>0);
        check(status[7],"loaded firmware responds");read_port(10,data);
        check(data==expected,$sformatf("loaded firmware returned %02h, expected %02h",data,expected));
    endtask
    task automatic version(input bit bank);
        send(8'he1);receive(2);receive(bank?1:2);
    endtask
    task automatic boot(input bit bank);
        @(negedge clk);cold_reset=1;requested_bank=bank;step(4);
        @(negedge clk);cold_reset=0;
        write_port(6,1);step(2);write_port(6,0);receive(8'haa);version(bank);
    endtask
    task automatic upload(input bit bank);
        @(negedge clk);cold_reset=1;requested_bank=bank;load_bank=bank;
        load_expected_crc32=bank?crc1:crc0;load_start=1;
        step(1);@(negedge clk);load_start=0;
        for(integer address=0;address<4096;address++)begin
            load_addr=13'(address);load_data=bank?anchor[address]:creative[address];load_write=1;
            step(1);@(negedge clk);
        end
        load_write=0;load_finish=1;step(1);@(negedge clk);load_finish=0;
        check(bank_valid[bank] && !load_error && !busy,"private image loaded through public write port");
    endtask
    initial begin
        if(!$value$plusargs("CRC0=%h",crc0) || !$value$plusargs("CRC1=%h",crc1))$fatal(1,"missing CRCs");
        $readmemh("creative.mem",creative);$readmemh("anchor.mem",anchor);
        step(5);@(negedge clk);reset_n=1;cold_reset=0;step(200);
        check(mcu_reset && !oscillator_enable && !irq && !dma_req,"missing image holds actual MCU in reset");
        for(integer bank=0;bank<2;bank++)begin
            upload(1'(bank));boot(1'(bank));
            send(8'he0);send(8'h69);receive(8'h96);
            send(8'hd1);send(8'h10);send(8'hc3);
            begin : wait_dac
                integer limit;limit=CLOCK_HZ/100;
                while(dac_raw!=8'hc3 && limit>0)begin step(1);limit--;end
                check(dac_raw==8'hc3,"loaded firmware controls actual DAC port");
            end
            @(negedge clk);requested_bank=~1'(bank);step(2);
            check(profile_pending && active_bank==1'(bank),"running MCU retains firmware selection");
            write_port(6,1);
            for(integer address=0;address<128;address++)saved_ram[address]=dut.mcu.memory.storage[address];
            step(64);
            for(integer address=0;address<128;address++)
                check(saved_ram[address]==dut.mcu.memory.storage[address],"warm DSP reset retains IRAM with loaded ROM");
            check(bank_valid[bank] && active_bank==1'(bank),"DSP reset neither unloads ROM nor applies profile");
            write_port(6,0);receive(8'haa);version(1'(bank));
        end
        // Single-byte playback and capture exercise the production DMA wiring.
        send(8'h40);send(8'd156);send(8'h14);send(0);send(0);
        begin integer limit;limit=CLOCK_HZ/100;
            while(!dma_req && limit>0)begin step(1);limit--;end
            check(dma_req,"production playback DRQ");
        end
        @(negedge clk);dma_data=8'h72;dma_ack=1;step(1);@(negedge clk);dma_ack=0;
        begin integer limit;limit=CLOCK_HZ/100;
            while(dac_raw!=8'h72 && limit>0)begin step(1);limit--;end
            check(dac_raw==8'h72,"production playback reaches DAC");
        end
        boot(1);send(8'h40);send(8'd156);send(8'h24);send(0);send(0);
        begin integer limit;limit=CLOCK_HZ/100;
            while(!dma_req && limit>0)begin step(1);limit--;end
            check(dma_req && dma_rdata==8'h80,"production capture mailbox");
        end
        @(negedge clk);dma_from_device=1;dma_ack=1;step(1);@(negedge clk);dma_ack=0;
        check(!dut.mcu.bridge.dav_dsp,"capture never injects playback commands");
        step(CLOCK_HZ/1000);check(irq,"production capture completion IRQ");
        begin byte ignored;read_port(14,ignored);check(!irq,"production IRQ acknowledges");end
        dma_from_device=0;
        if(BANKS==2)boot(0);
        else begin
            @(negedge clk);cold_reset=1;requested_bank=0;step(4);
            @(negedge clk);cold_reset=0;step(200);
            check(mcu_reset && !oscillator_enable,"evicted single-bank image cannot execute");
        end
        check(!mailbox_overrun,"loaded MCU mailbox has no overrun");
        @(negedge clk);io_addr=16'h388;io_read=1;#1;
        check(io_selected && opl_read && io_rdata==8'hc6,"Snark OPL status");
        io_addr=16'h228;#1;check(io_selected && opl_read,"Snark OPL base alias");
        io_addr=16'h389;#1;check(io_selected && !opl_read && io_rdata==8'hff,"OPL data read floats high");
        io_addr=16'h220;io_read=0;io_write=1;#1;check(cms_write==1,"CMS chip zero");
        io_addr=16'h223;#1;check(cms_write==2,"CMS chip one");
        io_addr=16'h201;io_write=0;io_read=1;#1;check(io_selected,"Snark gameport");
        cms_enabled=0;gameport_enabled=0;step(3);
        check(io_selected && configuration_pending,"gameport menu is cold only");
        io_addr=16'h220;io_read=0;io_write=1;#1;check(cms_write==1,"CMS menu is cold only");
        cms_enabled=1;gameport_enabled=1;io_write=0;
        requested_card=1;step(3);check(active_card==2 && configuration_pending,"card menu cold only");
        write_port(6,1);step(8);check(active_card==2,"DSP reset does not change card menu");
        @(negedge clk);cold_reset=1;step(5);@(negedge clk);cold_reset=0;step(5);
        check(active_card==1 && mcu_reset && !irq && !dma_req,"AdLib holds MCU stopped");
        @(negedge clk);io_addr=16'h388;io_read=1;#1;
        check(io_selected && opl_read && io_rdata==8'hc6,"AdLib shares external OPL status");
        io_addr=16'h228;#1;check(!io_selected,"AdLib excludes SB alias");
        io_addr=16'h220;io_read=0;io_write=1;#1;check(cms_write==0,"AdLib excludes CMS");
        io_write=0;step(CLOCK_HZ/1000);check(audio_frames>10,"production emits PCM");
        @(negedge clk);requested_card=0;cold_reset=1;step(5);@(negedge clk);cold_reset=0;step(5);
        for(integer address=0;address<65536;address++)begin
            @(negedge clk);io_addr=16'(address);io_read=1;#1;
            check(!io_selected && !opl_read && !opl_write && cms_write==0,"None releases all ports");
        end
        io_read=0;check(!irq && !dma_req && !audio_valid && midi_tx,"None isolates card");
        check(bank_valid!=0,"card selection retains loaded ROM");
        $display("PASS PRODUCTION economy=%0d banks=%0d clock=%0d checks=%0d profiles=2",ECONOMY,BANKS,CLOCK_HZ,checks);
        $finish;
    end
    initial begin #1000000000;$fatal(1,"production timeout");end
endmodule
