// SPDX-License-Identifier: GPL-3.0-or-later
// Card MCU and duplex bridge with the Pro 2 port wiring, run with the real
// DSP 3.02 image supplied locally as program.mem. Recording and playback over
// DMA, direct conversion and high-speed recording. No firmware is included.
`timescale 1ns/1ps
module sb_card_mcu_pro2_tb;
    parameter integer CLOCK_HZ=50000000;
    parameter bit PRO2=1;
    localparam realtime HALF_NS=500000000.0/CLOCK_HZ;
    reg clk=0;always #(HALF_NS)clk=~clk;
    reg reset_n=0,enabled=1;
    reg [15:0] io_base=16'h220,io_addr=0;
    reg io_read=0,io_write=0;
    reg [7:0] io_wdata=0,dma_data=0,rom_data=0,adc_sample=8'h40;
    reg dma_ack=0,dma_from_device=0,midi_rx=1;
    wire selected,dma_req,irq,pcm_valid,mailbox_overrun,midi_tx,oscillator_enable;
    wire dac_mute,adc_read_n,record_stereo,aux_p22,sample_request,byte_taken;
    wire [7:0] io_rdata,dma_rdata,dac_raw;
    wire [15:0] rom_addr;
    wire signed [15:0] pcm;
    reg [7:0] rom[0:4095];
    integer checks=0,cycles=0,adc_reads=0;
    reg adc_read_old=1;
    sb_card_mcu #(.CLOCK_HZ(CLOCK_HZ),.PRO2(PRO2)) dut(.*,.io_selected(selected));
    always @(posedge clk)begin
        cycles<=cycles+1;
        if(oscillator_enable)rom_data<=rom[rom_addr[11:0]];
        // The converter presents the next value once a sample has been read.
        adc_read_old<=adc_read_n;
        if(adc_read_old && !adc_read_n)adc_reads<=adc_reads+1;
        if(!adc_read_old && adc_read_n)adc_sample<=adc_sample+8'd3;
    end
    task automatic check(input bit ok,input string msg);
        if(!ok)$fatal(1,"CHECK %s cycles=%0d pc=%04h",msg,cycles,rom_addr);
        checks++;
    endtask
    task automatic step(input integer n);repeat(n)begin @(posedge clk);#1;end endtask
    task automatic read_port(input integer off,output byte value);
        @(negedge clk);io_addr=io_base+16'(off);io_read=1;#1;value=io_rdata;
        step(1);@(negedge clk);io_read=0;
    endtask
    task automatic write_port(input integer off,input byte value);
        @(negedge clk);io_addr=io_base+16'(off);io_wdata=value;io_write=1;
        step(1);@(negedge clk);io_write=0;
    endtask
    task automatic send(input byte value);
        byte status;integer limit;limit=CLOCK_HZ/5;
        do begin read_port(12,status);limit--;end while(status[7] && limit>0);
        check(!status[7],"DSP ready before write");write_port(12,value);
    endtask
    task automatic receive(input byte expected,input string msg);
        byte status,value;integer limit;limit=CLOCK_HZ/100;
        do begin read_port(14,status);limit--;end while(!status[7] && limit>0);
        check(status[7],"response arrives");read_port(10,value);
        check(value==expected,$sformatf("%s: got %02h expected %02h",msg,value,expected));
    endtask
    task automatic dsp_reset;
        write_port(6,1);step(CLOCK_HZ/1000000*4);write_port(6,0);receive(8'haa,"reset");
    endtask
    task automatic wait_irq(input string msg);
        integer limit;byte value;limit=CLOCK_HZ/100;
        while(!irq && limit>0)begin step(1);limit--;end
        check(irq,msg);read_port(14,value);check(!irq,"IRQ acknowledged");
    endtask
    // One DMA cycle from the PC to the card (playback).
    task automatic play(input byte value);
        integer limit;limit=CLOCK_HZ/100;
        while(!dma_req && limit>0)begin step(1);limit--;end
        check(dma_req,"playback DMA request");
        @(negedge clk);dma_from_device=0;dma_data=value;dma_ack=1;step(1);
        @(negedge clk);dma_ack=0;
        limit=CLOCK_HZ/100;
        while(dac_raw!=value && limit>0)begin step(1);limit--;end
        check(dac_raw==value,$sformatf("DAC reaches %02h",value));
    endtask
    // One DMA cycle from the card to the PC (recording).
    task automatic record(input byte expected);
        integer limit;byte value;limit=CLOCK_HZ/100;
        while(!dma_req && limit>0)begin step(1);limit--;end
        check(dma_req,"recording DMA request");
        @(negedge clk);dma_from_device=1;dma_ack=1;#1;value=dma_rdata;step(1);
        @(negedge clk);dma_ack=0;dma_from_device=0;
        check(value==expected,$sformatf("recorded %02h expected %02h",value,expected));
    endtask
    initial begin : suite
        integer seen;byte first;
        $readmemh("program.mem",rom);
        step(6);reset_n=1;dsp_reset();
        send(8'he1);receive(3,"version major");receive(2,"version minor");
        check(!record_stereo && !aux_p22,"cold start clears P2.3 and P2.2");
        // Direct conversion.
        seen=adc_reads;first=adc_sample;send(8'h20);
        receive(first,"direct sample returns the converter value");
        check(adc_reads==seen+1,"one P2.4 strobe per direct sample");
        // Playback over DMA through the duplex bridge.
        send(8'hd1);send(8'h40);send(8'd200);send(8'h14);send(2);send(0);
        play(8'h31);check(!irq,"block not finished after one byte");
        play(8'h82);play(8'hc3);wait_irq("playback block IRQ");
        check(!dac_mute,"speaker on during playback");
        // Recording over DMA, single block of four samples.
        seen=adc_reads;first=adc_sample;send(8'h24);send(3);send(0);
        for(integer i=0;i<4;i++)record(first+8'(3*i));
        wait_irq("recording block IRQ");
        check(adc_reads==seen+4,"one P2.4 strobe per recorded sample");
        // Recording with auto-init, two blocks of three samples.
        send(8'h48);send(2);send(0);first=adc_sample;send(8'h2c);
        for(integer block_no=0;block_no<2;block_no++)begin
            for(integer i=0;i<3;i++)record(first+8'(3*(3*block_no+i)));
            wait_irq("auto-init recording IRQ");
        end
        // DAh ends auto-init after the block in progress.
        first=adc_sample;send(8'hda);
        for(integer i=0;i<3;i++)record(first+8'(3*i));
        wait_irq("last auto-init block IRQ");
        step(CLOCK_HZ/2000);check(!dma_req,"no request after the stream ends");
        // High-speed recording, one block of three samples.
        send(8'h48);send(2);send(0);first=adc_sample;send(8'h99);
        for(integer i=0;i<3;i++)record(first+8'(3*i));
        wait_irq("high-speed recording IRQ");
        send(8'he1);receive(3,"version major after high speed");receive(2,"version minor after high speed");
        // Stereo recording select.
        send(8'ha8);send(8'he1);receive(3,"version");receive(2,"version");
        check(record_stereo && !aux_p22,"A8h raises P2.3");
        send(8'ha0);send(8'he1);receive(3,"version");receive(2,"version");
        check(!record_stereo,"A0h lowers P2.3");
        check(!mailbox_overrun,"no mailbox overrun");
        $display("PASS CARD MCU PRO2 firmware=3.2 clock=%0d checks=%0d",CLOCK_HZ,checks);
        $finish;
    end
    initial begin #1000000000;$fatal(1,"card MCU Pro 2 suite timeout");end
endmodule
