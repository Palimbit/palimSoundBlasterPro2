// SPDX-License-Identifier: GPL-3.0-or-later
`timescale 1ns/1ps
module sb_mcu_tb;
    parameter integer CLOCK_HZ=50000000, MAJOR=2, MINOR=1;
    localparam realtime HALF_NS=500000000.0/CLOCK_HZ;
    reg clk=0;always #(HALF_NS)clk=~clk;
    reg reset_n=0,enabled=1;
    reg [15:0] io_base=16'h220,io_addr=0;
    reg io_read=0,io_write=0;
    reg [7:0] io_wdata=0,dma_data=0,rom_data=0;
    reg dma_ack=0,mic_less_than_dac=1,midi_rx=1;
    reg [7:0] adc_data=8'h5c;
    wire adc_read_n,record_stereo,aux_p22;
    integer adc_reads=0;reg adc_read_old=1;
    wire selected,dma_req,irq,pcm_valid,mailbox_overrun,midi_tx,oscillator_enable;
    wire [7:0] io_rdata;
    wire [15:0] rom_addr;
    wire signed [15:0] pcm;
    reg [7:0] rom[0:4095];
    integer checks=0,cycles=0,oscillators=0;
    sb_mcu #(.CLOCK_HZ(CLOCK_HZ),.PRO2(MAJOR==3)) dut(.*,.io_selected(selected));
    always @(posedge clk)begin
        cycles<=cycles+1;
        adc_read_old<=adc_read_n;if(adc_read_old && !adc_read_n)adc_reads<=adc_reads+1;
        if(oscillator_enable)begin rom_data<=rom[rom_addr[11:0]];oscillators<=oscillators+1;end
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
    task automatic receive(input byte expected);
        byte status,value;integer limit;limit=CLOCK_HZ/100;
        do begin read_port(14,status);limit--;end while(!status[7] && limit>0);
        check(status[7],"response arrives");read_port(10,value);
        check(value==expected,$sformatf("response got %02h expected %02h",value,expected));
    endtask
    task automatic wait_dac(input byte value);
        integer limit;limit=CLOCK_HZ/100;
        while(dut.p1!=value && limit>0)begin step(1);limit--;end
        check(dut.p1==value,$sformatf("actual MCU DAC reaches %02h",value));
    endtask
    task automatic grant(input byte value);
        integer limit;limit=CLOCK_HZ/100;
        while(!dma_req && limit>0)begin step(1);limit--;end
        check(dma_req,"firmware requests DMA");
        @(negedge clk);dma_data=value;dma_ack=1;step(1);
        @(negedge clk);dma_ack=0;wait_dac(value);
    endtask
    task automatic dsp_reset;
        write_port(6,1);step(CLOCK_HZ/1000000*4);write_port(6,0);receive(8'haa);
    endtask
    task automatic wait_irq(input string msg);
        integer limit;byte value;limit=CLOCK_HZ/100;
        while(!irq && limit>0)begin step(1);limit--;end
        check(irq,msg);read_port(14,value);
    endtask
    // DSP 3.02 only: the ports and commands the 2.0 card does not have.
    task automatic pro2;
        integer seen;byte value;
        check(!record_stereo && !aux_p22,"cold start clears P2.3 and P2.2");
        // 20h reads the converter through P1 with one P2.4 strobe.
        seen=adc_reads;adc_data=8'h5c;send(8'h20);receive(8'h5c);
        check(adc_reads==seen+1,"one P2.4 strobe per direct sample");
        adc_data=8'ha3;send(8'h20);receive(8'ha3);
        // A8h/A0h select stereo/mono recording on P2.3. ACh also raises P2.2
        // and A8h lowers it; A0h and an idle unimplemented command (60h) leave it.
        send(8'ha8);send(8'he1);receive(3);receive(2);
        check(record_stereo && !aux_p22,"A8h raises P2.3 only");
        send(8'ha0);send(8'he1);receive(3);receive(2);
        check(!record_stereo && !aux_p22,"A0h lowers P2.3");
        send(8'hac);send(8'he1);receive(3);receive(2);
        check(record_stereo && aux_p22,"ACh raises P2.3 and P2.2");
        send(8'h60);send(8'he1);receive(3);receive(2);
        check(record_stereo && aux_p22,"an idle unimplemented command changes nothing");
        send(8'ha0);send(8'he1);receive(3);receive(2);
        check(!record_stereo && aux_p22,"A0h lowers P2.3 and leaves P2.2");
        send(8'ha8);send(8'he1);receive(3);receive(2);
        check(record_stereo && !aux_p22,"A8h lowers P2.2");
        send(8'ha0);
        // 91h: one high-speed block of three bytes, then the DSP takes commands again.
        send(8'hd1);send(8'h40);send(8'd200);send(8'h48);send(2);send(0);send(8'h91);
        grant(8'h15);check(!irq,"high-speed block not finished after one byte");
        grant(8'h26);grant(8'h37);wait_irq("high-speed single block IRQ");
        send(8'he1);receive(3);receive(2);
        // 90h: auto-init high speed runs until a reset, which keeps the state
        // (speaker still on) instead of starting cold.
        send(8'h90);
        for(integer block_no=0;block_no<2;block_no++)begin
            grant(8'h41);grant(8'h52);grant(8'h63);wait_irq("high-speed auto-init IRQ");
        end
        dsp_reset();check(!dut.p2[0],"reset in high speed keeps the speaker on");
        send(8'he1);receive(3);receive(2);
        dsp_reset();check(dut.p2[0],"an ordinary reset starts cold, speaker off");
        check(!mailbox_overrun,"no mailbox overrun in the 3.02 section");
    endtask
    initial begin : suite
        integer limit,t0,c0,o0;byte value;
        $readmemh("program.mem",rom);
        step(6);reset_n=1;write_port(6,1);step(CLOCK_HZ/1000000*4);
        check(!irq && !dma_req,"reset clears external latches");
        write_port(6,0);receive(8'haa);
        send(8'he1);receive(8'(MAJOR));receive(8'(MINOR));
        send(8'he0);send(8'h69);receive(8'h96);
        send(8'he4);send(8'h5a);send(8'he8);receive(8'h5a);
        send(8'hd1);
        send(8'h10);send(8'h80);wait_dac(8'h80);
        send(8'h10);send(8'h00);wait_dac(8'h00);check(pcm==-32768,"unmuted negative PCM");
        send(8'h10);send(8'hff);wait_dac(8'hff);check(pcm==32512,"unmuted positive PCM");
        send(8'h40);send(8'd200);send(8'h14);send(2);send(0);
        grant(8'h31);check(!irq,"first DMA byte does not complete block");
        grant(8'h82);check(!irq,"second DMA byte does not complete block");
        grant(8'hc3);
        limit=CLOCK_HZ/100;
        while(!irq && limit>0)begin step(1);limit--;end
        check(irq && !dma_req,"firmware final IRQ and DMA disable");
        step(300);check(irq,"IRQ latch retained");read_port(14,value);check(!irq,"IRQ read acknowledgement");
        send(8'hf2);limit=CLOCK_HZ/100;
        while(!irq && limit>0)begin step(1);limit--;end
        check(irq,"software-triggered IRQ executed by firmware");read_port(14,value);
        // Two auto-init blocks exercise timer-driven firmware, not a host loop
        // restarting single-cycle commands. Reset deliberately ends this test.
        send(8'h48);send(2);send(0);send(8'h1c);
        for(integer block_no=0;block_no<2;block_no++)begin
            grant(8'h24);grant(8'h68);grant(8'hac);
            limit=CLOCK_HZ/100;
            while(!irq && limit>0)begin step(1);limit--;end
            check(irq,"auto-init block IRQ");read_port(14,value);
            check(!irq,"auto-init IRQ acknowledged without stopping stream");
        end
        write_port(6,1);step(CLOCK_HZ/1000000*4);write_port(6,0);receive(8'haa);
        c0=cycles;o0=oscillators;step(CLOCK_HZ/1000);
        check(oscillators-o0>=11999 && oscillators-o0<=12001,"12 MHz oscillator enable cadence over 1 ms");
        check(!mailbox_overrun,"well-behaved host/DMA never overwrites mailbox");
        write_port(6,1);step(CLOCK_HZ/1000000*4);write_port(6,0);receive(8'haa);
        send(8'he1);receive(8'(MAJOR));receive(8'(MINOR));
        if(MAJOR==3)pro2();
        $display("PASS MCU firmware=%0d.%0d clock=%0d checks=%0d",MAJOR,MINOR,CLOCK_HZ,checks);
        $finish;
    end
    initial begin #1000000000;$fatal(1,"MCU suite timeout");end
endmodule
