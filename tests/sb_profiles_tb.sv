// SPDX-License-Identifier: GPL-3.0-or-later
`timescale 1ns/1ps
module sb_profiles_tb;
    parameter integer CLOCK_HZ=50000000;
    localparam realtime HALF_NS=500000000.0/CLOCK_HZ;
    reg clk=0;always #(HALF_NS)clk=~clk;
    reg reset_n=0,enabled=1;
    reg [1:0] requested_profile=0;
    wire [1:0] active_profile;
    wire profile_pending;
    reg [15:0] io_base=16'h220,io_addr=0;
    reg io_read=0,io_write=0;
    reg [7:0] io_wdata=0,dma_data=0,rom_data=0;
    reg dma_ack=0,mic_less_than_dac=1,midi_rx=1;
    wire io_selected,dma_req,irq,pcm_valid,mailbox_overrun,unsupported,underrun;
    wire midi_tx,rom_profile,rom_active,oscillator_enable;
    wire [7:0] io_rdata;
    wire [15:0] rom_addr;
    wire signed [15:0] pcm;
    reg [7:0] creative[0:4095],anchor[0:4095],saved_ram[0:127];
    integer checks=0,cycles=0,passed_profiles=0;
    sb_profiles #(.CLOCK_HZ(CLOCK_HZ)) dut(.*);
    always @(posedge clk)begin
        cycles<=cycles+1;
        if(oscillator_enable)rom_data<=rom_addr<4096?
            (rom_profile?anchor[rom_addr[11:0]]:creative[rom_addr[11:0]]):8'hff;
    end
    task automatic check(input bit ok,input string msg);
        if(!ok)$fatal(1,"CHECK %s clock=%0d profile=%0d cycle=%0d",msg,CLOCK_HZ,active_profile,cycles);
        checks++;
    endtask
    task automatic step(input integer n);repeat(n)begin @(posedge clk);#1;end endtask
    task automatic write_port(input integer off,input byte value);
        @(negedge clk);io_addr=io_base+16'(off);io_wdata=value;io_write=1;
        step(1);@(negedge clk);io_write=0;
    endtask
    task automatic read_port(input integer off,output byte value);
        @(negedge clk);io_addr=io_base+16'(off);io_read=1;#1;value=io_rdata;
        step(1);@(negedge clk);io_read=0;
    endtask
    task automatic send(input byte value);
        byte status;integer limit;limit=CLOCK_HZ/5;
        do begin read_port(12,status);limit--;end while(status[7] && limit>0);
        check(!status[7],"selected DSP ready");write_port(12,value);
    endtask
    task automatic receive(input byte expected);
        byte status,value;integer limit;limit=CLOCK_HZ/100;
        do begin read_port(14,status);limit--;end while(!status[7] && limit>0);
        check(status[7],"selected DSP response arrives");read_port(10,value);
        check(value==expected,$sformatf("response %02h expected %02h",value,expected));
    endtask
    task automatic version(input integer profile);
        send(8'he1);receive(profile==2?1:2);receive(profile==0?2:profile==1?1:5);
    endtask
    task automatic boot(input reg [1:0] profile);
        @(negedge clk);reset_n=0;requested_profile=profile;
        #1;check(!dma_req && !irq && pcm==0 && !pcm_valid,"machine reset isolates audio and DMA");
        step(5);check(active_profile==profile,"reset applies requested profile");
        @(negedge clk);reset_n=1;step(1);
        check(!profile_pending,"profile applied acknowledgement");
        check(rom_active==(profile<2),"only MCU profiles enable external ROM");
        if(profile!=3)begin
            write_port(6,1);
            // Deliberately release DSP reset before the cold IRAM clear ends.
            step(2);write_port(6,0);receive(8'haa);version(profile);
        end
    endtask
    task automatic wait_pcm(input byte value);
        integer limit;integer expected;
        expected=($unsigned(value)-128)*256;limit=CLOCK_HZ/100;
        while(pcm!=expected && limit>0)begin step(1);limit--;end
        check(pcm==expected,$sformatf("common PCM sample %02h",value));
    endtask
    task automatic wait_dma;
        integer limit;limit=CLOCK_HZ/100;
        while(!dma_req && limit>0)begin step(1);limit--;end
        check(dma_req,"DMA routed from selected implementation");
    endtask
    task automatic grant(input byte value);
        wait_dma();@(negedge clk);dma_data=value;dma_ack=1;
        step(1);@(negedge clk);dma_ack=0;wait_pcm(value);
    endtask
    task automatic wait_irq;
        integer limit;limit=CLOCK_HZ/100;
        while(!irq && limit>0)begin step(1);limit--;end
        check(irq,"selected implementation final IRQ");
    endtask
    initial begin : suite
        byte value;
        $readmemh("creative.mem",creative);$readmemh("anchor.mem",anchor);
        step(4);
        for(integer profile=0;profile<3;profile++)begin
            boot(2'(profile));
            send(8'he0);send(8'h69);receive(8'h96);
            send(8'hd1);send(8'h10);send(8'h00);wait_pcm(8'h00);
            send(8'h10);send(8'hff);wait_pcm(8'hff);
            send(8'h40);send(8'd200);send(8'h14);send(2);send(0);
            wait_dma();
            @(negedge clk);requested_profile=profile==0?1:0;#1;
            check(profile_pending && active_profile==profile,"menu change stays pending during DMA");
            check(rom_profile==(profile==1),"ROM bank never switches during DMA");
            grant(8'h31);check(!irq,"no early IRQ for first byte");
            grant(8'h82);check(!irq,"no early IRQ for second byte");grant(8'hc3);
            wait_irq();step(5);check(irq,"IRQ remains with current profile");
            read_port(14,value);check(!irq,"common IRQ acknowledgement");
            check(!mailbox_overrun && !unsupported && !underrun,"common test has no diagnostic errors");
            write_port(6,1);
            if(profile<2)for(integer n=0;n<128;n++)saved_ram[n]=dut.mcu.memory.storage[n];
            step(64);
            if(profile<2)for(integer n=0;n<128;n++)check(saved_ram[n]==dut.mcu.memory.storage[n],"DSP reset preserves IRAM");
            check(active_profile==profile && profile_pending,"DSP reset does not apply menu choice");
            write_port(6,0);receive(8'haa);version(profile);
            passed_profiles++;
        end
        // A machine reset cancels a pending byte and isolates a coincident ack.
        boot(0);send(8'hd1);send(8'h40);send(200);send(8'h14);send(0);send(0);wait_dma();
        @(negedge clk);requested_profile=1;dma_ack=1;dma_data=8'hde;reset_n=0;
        #1;check(!dma_req && !irq && pcm==0,"switch reset rejects stale DMA ack");
        step(5);@(negedge clk);dma_ack=0;reset_n=1;
        write_port(6,0);receive(8'haa);version(1);
        check(!irq && !dma_req && !mailbox_overrun,"new firmware starts without old transaction");
        // Invalid test/guest accesses cannot wake the disabled implementations.
        boot(3);read_port(14,value);check(value==8'hff,"disabled DSP absent response");
        write_port(12,8'hd1);write_port(12,8'h10);write_port(12,8'hff);
        @(negedge clk);dma_ack=1;step(300);check(!dma_req && !irq && pcm==0 && midi_tx,"disabled chip inert");
        dma_ack=0;io_addr=16'h388;#1;check(!io_selected,"OPL2 remains outside profile selector");
        // Resume the HDL option after a disabled card and a changed base.
        io_base=16'h240;boot(2);check(!rom_active && !oscillator_enable,"inactive MCU cannot run ROM");
        $display("PASS PROFILES clock=%0d common_profiles=%0d checks=%0d",CLOCK_HZ,passed_profiles,checks);
        $finish;
    end
    initial begin #1000000000;$fatal(1,"profile suite timeout");end
endmodule
