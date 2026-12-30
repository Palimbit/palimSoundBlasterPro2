// SPDX-License-Identifier: GPL-3.0-or-later
`timescale 1ns/1ps
module sb_loaded_firmware_tb #(parameter integer BANKS=2,CLOCK_HZ=50000000,INTEL_RAM=0,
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
    sb_firmware_store #(.BANKS(BANKS),.INTEL_RAM(INTEL_RAM),.DEVICE_FAMILY(DEVICE_FAMILY)) store(.*,
        .rom_enable(oscillator_enable),.rom_addr(rom_addr[11:0]));
    sb_card_mcu #(.CLOCK_HZ(CLOCK_HZ)) mcu(
        .clk(clk),.reset_n(!mcu_reset),.enabled(1'b1),.io_base(16'h220),
        .io_addr(io_addr),.io_read(io_read),.io_write(io_write),.io_wdata(io_wdata),
        .io_selected(io_selected),.io_rdata(io_rdata),.dma_req(dma_req),
        .dma_ack(1'b0),.dma_data(8'd0),.dma_from_device(1'b0),.dma_rdata(),
        .irq(irq),.pcm(pcm),.pcm_valid(pcm_valid),.mailbox_overrun(mailbox_overrun),
        .adc_sample(8'h80),.midi_rx(1'b1),.midi_tx(midi_tx),.rom_addr(rom_addr),
        .rom_data(rom_data),.dac_raw(dac_raw),.oscillator_enable(oscillator_enable));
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
            for(integer address=0;address<128;address++)saved_ram[address]=mcu.memory.storage[address];
            step(64);
            for(integer address=0;address<128;address++)
                check(saved_ram[address]==mcu.memory.storage[address],"warm DSP reset retains IRAM with loaded ROM");
            check(bank_valid[bank] && active_bank==1'(bank),"DSP reset neither unloads ROM nor applies profile");
            write_port(6,0);receive(8'haa);version(1'(bank));
        end
        if(BANKS==2)boot(0);
        else begin
            @(negedge clk);cold_reset=1;requested_bank=0;step(4);
            @(negedge clk);cold_reset=0;step(200);
            check(mcu_reset && !oscillator_enable,"evicted single-bank image cannot execute");
        end
        check(!mailbox_overrun,"loaded MCU mailbox has no overrun");
        $display("PASS LOADED MCU banks=%0d clock=%0d checks=%0d profiles=2",BANKS,CLOCK_HZ,checks);
        $finish;
    end
    initial begin #1000000000;$fatal(1,"loaded MCU timeout");end
endmodule
