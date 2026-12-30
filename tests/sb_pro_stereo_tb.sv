// SPDX-License-Identifier: GPL-3.0-or-later
// Stereo digitized sound through the card MCU (Pro 2 wiring), the mixer
// register file and the stereo switch, driven the way Creative's programming
// guide prescribes and run with the real DSP 3.02 image supplied locally as
// program.mem. Checks the switch hypothesis of docs/pro2/stereo-switch.md,
// not the behaviour of a real card. No firmware is included.
`timescale 1ns/1ps
module sb_pro_stereo_tb;
    parameter integer CLOCK_HZ=50000000;
    localparam realtime HALF_NS=500000000.0/CLOCK_HZ;
    reg clk=0;always #(HALF_NS)clk=~clk;
    reg reset_n=0,enabled=1,first_left=1;
    reg [15:0] io_base=16'h220,io_addr=0;
    reg io_read=0,io_write=0;
    reg [7:0] io_wdata=0,dma_data=0,rom_data=0,adc_sample=8'h80;
    reg dma_ack=0,dma_from_device=0,midi_rx=1;
    wire dsp_selected,mixer_selected,dma_req,irq,pcm_valid,mailbox_overrun,midi_tx,oscillator_enable;
    wire dac_mute,adc_read_n,record_stereo,aux_p22,sample_request,byte_taken;
    wire [7:0] dsp_rdata,mixer_rdata,dma_rdata,dac_raw,left,right;
    wire [7:0] io_rdata=mixer_selected?mixer_rdata:dsp_rdata;
    wire [15:0] rom_addr;
    wire signed [15:0] pcm;
    wire [5:0] voice_volume,master_volume,fm_volume,cd_volume,line_volume;
    wire [1:0] mic_volume,input_source;
    wire input_filter_high,input_filter_bypass,output_filter_bypass,stereo,reset_pulse,output_write_pulse;
    wire right_selected;
    reg [7:0] rom[0:4095];
    integer checks=0,cycles=0;
    sb_card_mcu #(.CLOCK_HZ(CLOCK_HZ),.PRO2(1)) dsp(.*,.io_selected(dsp_selected),.io_rdata(dsp_rdata));
    sb_pro_mixer mixer(.*,.io_selected(mixer_selected),.io_rdata(mixer_rdata));
    sb_pro_stereo #(.CLOCK_HZ(CLOCK_HZ)) switch(.*,.restart(reset_pulse || output_write_pulse));
    always @(posedge clk)begin
        cycles<=cycles+1;
        if(oscillator_enable)rom_data<=rom[rom_addr[11:0]];
    end
    task automatic check(input bit ok,input string msg);
        if(!ok)$fatal(1,"CHECK %s cycles=%0d left=%02h right=%02h dac=%02h",msg,cycles,left,right,dac_raw);
        checks++;
    endtask
    task automatic step(input integer n);repeat(n)begin @(posedge clk);#1;end endtask
    task automatic settle;step(CLOCK_HZ/100000);endtask   // 10 us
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
    task automatic mixer_set(input byte index,input byte value);write_port(4,index);write_port(5,value);endtask
    task automatic wait_irq(input string msg);
        integer limit;byte value;limit=CLOCK_HZ/100;
        while(!irq && limit>0)begin step(1);limit--;end
        check(irq,msg);read_port(14,value);
    endtask
    // One DMA byte to the card; returns once the DSP has put it on the DAC.
    task automatic play(input byte value);
        integer limit;limit=CLOCK_HZ/100;
        while(!dma_req && limit>0)begin step(1);limit--;end
        check(dma_req,"DMA request");
        @(negedge clk);dma_from_device=0;dma_data=value;dma_ack=1;step(1);
        @(negedge clk);dma_ack=0;
        limit=CLOCK_HZ/100;
        while(dac_raw!=value && limit>0)begin step(1);limit--;end
        check(dac_raw==value,$sformatf("DAC reaches %02h",value));
        settle();
    endtask
    // Creative's sequence: stereo bit, one silent byte by single-cycle DMA,
    // time constant, output filter off, then the stream in high-speed mode.
    task automatic start_stereo(input integer bytes,input byte held);
        mixer_set(8'h0e,8'h02);
        send(8'h14);send(0);send(0);play(8'h80);wait_irq("silent byte IRQ");
        check(stereo && left==8'h80 && right==held,"silent byte went to the left channel");
        send(8'h40);send(8'd200);
        mixer_set(8'h0e,8'h22);
        send(8'h48);send(8'(bytes-1));send(0);send(8'h91);
    endtask
    initial begin : suite
        $readmemh("program.mem",rom);
        step(6);reset_n=1;
        write_port(6,1);step(CLOCK_HZ/1000000*4);write_port(6,0);receive(8'haa,"reset");
        send(8'he1);receive(3,"version major");receive(2,"version minor");
        send(8'hd1);send(8'h40);send(8'd200);
        // Mono: both channels follow the DAC.
        send(8'h10);send(8'h47);
        begin integer limit;limit=CLOCK_HZ/100;while(dac_raw!=8'h47 && limit>0)begin step(1);limit--;end end
        check(!stereo && left==8'h47 && right==8'h47,"mono: both channels follow the DAC");
        // Stereo with Creative's order: the silent byte goes left; writing the
        // output control restarts the switch, so the stream starts on the left.
        start_stereo(8,8'h47);
        check(left==8'h80 && right==8'h80,"filter write restarts the switch");
        play(8'h10);check(left==8'h10 && right==8'h80,"L0 on the left, right holds");
        play(8'ha0);check(left==8'h10 && right==8'ha0,"R0 on the right, left holds");
        play(8'h11);check(left==8'h11 && right==8'ha0,"L1");
        play(8'ha1);check(left==8'h11 && right==8'ha1,"R1");
        // A byte equal to the one before it causes no change on the DAC port.
        play(8'ha1);check(left==8'ha1 && right==8'ha1,"equal byte reaches its channel");
        play(8'h55);check(left==8'ha1 && right==8'h55,"R2");
        play(8'h55);check(left==8'h55 && right==8'h55,"equal byte reaches the left channel");
        play(8'h13);check(left==8'h55 && right==8'h13,"R3");
        wait_irq("stereo block IRQ");
        // Writing the output control restarts the switch.
        mixer_set(8'h0e,8'h22);
        send(8'h14);send(1);send(0);
        play(8'h61);check(left==8'h61,"restart: first byte goes left");
        play(8'h62);check(left==8'h61 && right==8'h62,"restart: second byte goes right");
        wait_irq("restart block IRQ");
        // The opposite order, kept as an option: first byte to the right.
        first_left=0;mixer_set(8'h0e,8'h22);
        send(8'h14);send(1);send(0);
        play(8'h71);check(right==8'h71,"first_left=0: first byte goes right");
        play(8'h72);check(left==8'h72 && right==8'h71,"first_left=0: second byte goes left");
        wait_irq("first_left=0 block IRQ");
        first_left=1;
        // An odd number of bytes leaves the channels exchanged until a restart.
        mixer_set(8'h0e,8'h22);
        send(8'h14);send(2);send(0);
        play(8'h21);play(8'h22);play(8'h23);wait_irq("odd block IRQ");
        check(left==8'h23 && right==8'h22,"odd block ends on the left channel");
        send(8'h14);send(1);send(0);
        play(8'h31);check(right==8'h31,"without a restart the next block starts on the right");
        play(8'h32);wait_irq("following block IRQ");
        // Mixer reset returns to mono.
        mixer_set(8'h00,8'h00);step(4);
        check(!stereo && left==dac_raw && right==dac_raw,"mixer reset: mono again");
        send(8'h10);send(8'h99);
        begin integer limit;limit=CLOCK_HZ/100;while(dac_raw!=8'h99 && limit>0)begin step(1);limit--;end end
        check(left==8'h99 && right==8'h99,"mono after reset follows the DAC");
        check(!mailbox_overrun,"no mailbox overrun");
        $display("PASS PRO STEREO firmware=3.2 clock=%0d checks=%0d",CLOCK_HZ,checks);
        $finish;
    end
    initial begin #1000000000;$fatal(1,"stereo suite timeout");end
endmodule
