// SPDX-License-Identifier: GPL-3.0-or-later
`timescale 1ns/1ps
module sb_opl_peripherals_tb;
    parameter integer CLOCK_HZ=50000000;
    integer minor=2;
    localparam realtime HALF_NS=500000000.0/CLOCK_HZ;
    localparam integer BIT_CYCLES=(CLOCK_HZ+15625)/31250;
    reg clk=0;always #(HALF_NS)clk=~clk;
    reg reset_n=0;
    reg [1:0] requested_profile=0;
    wire [1:0] active_profile;
    reg [15:0] io_base=16'h220;
    wire [15:0] io_addr;
    wire io_read,io_write,io_selected,dma_ack,dma_from_device;
    wire [7:0] io_wdata,io_rdata,dma_data,dma_rdata;
    wire dma_req,irq;
    reg [7:0] adc_sample=128,rom_data=0;
    reg midi_rx=1;
    wire midi_tx,mailbox_overrun,oscillator_enable,rom_bank;
    wire [7:0] dac_raw;
    wire [15:0] rom_addr;
    reg cms_enabled=1,gameport_enabled=1;
    reg [3:0] buttons_n=15,axis_connected=15;
    reg [95:0] axis_ticks=0;
    wire opl_read,opl_write,opl_a0,cms_a0;
    wire [1:0] cms_write;
    wire [7:0] sound_wdata;
    reg [7:0] opl_rdata=8'hc6;
    reg sample_enable=0;
    reg [1:0] opl_volume=0;
    wire iochrdy,opl_error,opl_pcm_valid;
    wire signed [15:0] opl_pcm;
    reg signed [15:0] cms0_left=0,cms0_right=0,cms1_left=0,cms1_right=0,aux_pcm=0;
    wire signed [15:0] audio_left,audio_right;
    wire audio_valid,audio_clipped,legacy_unsupported,legacy_underrun;
    reg aen=0,ior_n=1,iow_n=1,dack_n=1;
    reg [19:0] address=0;
    reg [7:0] write_data=0;
    wire [7:0] bus_data;
    wire bus_drive;
    reg [7:0] rom[0:4095];
    integer cycles=0,checks=0,trace,tx_count=0,opl_reads=0,opl_writes=0,cms0_writes=0,cms1_writes=0;
    integer bad_direction=0,bad_adc=0;
    bit tx_monitor=0;
    byte tx_bytes[0:63];
    sb_card_opl_system #(.CLOCK_HZ(CLOCK_HZ),.INTERNAL_CMS(1)) dut(.*);
    assign dma_ack=dut.card.dma_ack;
    assign dma_from_device=dut.card.dma_from_device;
    assign dma_rdata=dut.card.dma_rdata;
    task automatic check(input bit ok,input string msg);
        if(!ok)$fatal(1,"CHECK %s cycles=%0d pc=%04h",msg,cycles,rom_addr);
        checks++;
    endtask
    task automatic step(input integer n);repeat(n)begin @(posedge clk);#1;end endtask
    always @(posedge clk)begin
        cycles<=cycles+1;
        if(oscillator_enable)rom_data<=rom_addr<4096?rom[rom_addr[11:0]]:8'hff;
        if(opl_read)opl_reads++;
        if(opl_write)opl_writes++;
        if(cms_write[0])cms0_writes++;
        if(cms_write[1])cms1_writes++;
    end
    // Independent bit-level decoder watches the real JT8051 UART pin.
    initial forever begin : decode_tx
        byte value;
        @(negedge midi_tx);
        if(tx_monitor)begin
            step(BIT_CYCLES/2);check(!midi_tx,"MIDI TX start bit");
            for(integer b=0;b<8;b++)begin step(BIT_CYCLES);value[b]=midi_tx;end
            step(BIT_CYCLES);check(midi_tx,"MIDI TX stop bit at 31250 baud");
            tx_bytes[tx_count]=value;tx_count++;
            $fdisplay(trace,"midi_tx,%0d,%0d",cycles,int'({1'b0,value}));
        end
    end
    task automatic rd_addr(input logic[19:0] addr,output byte value,input integer hold=1);
        @(negedge clk);address=addr;ior_n=0;#1;value=bus_data;
        check(bus_drive,"selected ISA read drives byte bus");
        step(hold);@(negedge clk);ior_n=1;step(1);
    endtask
    task automatic wr_addr(input logic[19:0] addr,input byte value,input integer hold=1);
        @(negedge clk);address=addr;write_data=value;iow_n=0;
        step(hold);@(negedge clk);iow_n=1;step(1);
    endtask
    task automatic rd(input integer off,output byte value);rd_addr(20'(io_base)+20'(off),value);endtask
    task automatic wr(input integer off,input byte value);wr_addr(20'(io_base)+20'(off),value);endtask
    task automatic send(input byte value);
        byte status;integer limit;limit=CLOCK_HZ/100;
        do begin rd(12,status);limit--;end while(status[7] && limit>0);
        check(!status[7],"DSP ready before host write");wr(12,value);
    endtask
    task automatic receive(input byte expected,input string label);
        byte value,status;integer limit;limit=CLOCK_HZ/100;
        do begin rd(14,status);limit--;end while(!status[7] && limit>0);
        check(status[7],"DSP response arrives");rd(10,value);
        check(value==expected,$sformatf("%s got=%02h expected=%02h",label,value,expected));
    endtask
    task automatic boot;
        tx_monitor=0;wr(6,1);step(CLOCK_HZ/250000);wr(6,0);receive(8'haa,"reset AA");
    endtask
    task automatic wait_dma;
        integer limit;limit=CLOCK_HZ/100;
        while(!dma_req && limit>0)begin step(1);limit--;end
        check(dma_req,"firmware DMA request arrives");
    endtask
    task automatic capture_grant(input byte expected,input integer delay_cycles=0);
        byte value;wait_dma();
        repeat(delay_cycles)begin step(1);check(dma_req,"capture DRQ retained under backpressure");
            check(dma_rdata==expected,"capture mailbox retained under backpressure");end
        @(negedge clk);aen=1;dack_n=0;ior_n=0;#1;value=bus_data;
        check(dma_ack && dma_from_device && bus_drive,"ISA DMA peripheral-to-memory direction");
        check(value==(expected^8'(bad_adc)),"capture DMA returns ADC sample");
        $fdisplay(trace,"adc_dma,%0d,%0d",cycles,int'({1'b0,value}));step(1);
        check(!dut.card.card.mcu.bridge.dav_pc,"capture DMA consumes output mailbox");
        check(!dut.card.card.mcu.bridge.dav_dsp,"capture DMA never injects a DSP command");
        check(!dma_req,"capture grant clears DRQ");
        step(3);check(!dma_ack,"held ISA DMA read produces one grant");
        check(bus_drive && bus_data==value,"ISA DMA read byte held through end of strobe");
        @(negedge clk);ior_n=1;dack_n=1;aen=0;step(1);
    endtask
    task automatic block_capture(input integer command,input integer length,input bit autoinit);
        byte ignored;integer limit;
        boot();send(8'h40);send(command>=32'h90 ? 8'd233 : 8'd131);
        if(autoinit || command>=32'h90)begin send(8'h48);send(8'(length-1));send(8'((length-1)>>8));send(8'(command));end
        else begin send(8'(command));send(8'(length-1));send(8'((length-1)>>8));end
        for(integer block_no=0;block_no<(autoinit?2:1);block_no++)begin
            for(integer n=0;n<length;n++)begin
                capture_grant(adc_sample,n==1?CLOCK_HZ/250000:0);
                // Keep input constant until a completed SAR sample is consumed.
            end
            limit=CLOCK_HZ/100;
            while(!irq && limit>0)begin step(1);limit--;end
            check(irq,"ADC block completion IRQ");rd(14,ignored);check(!irq,"ADC IRQ acknowledgement");
        end
        boot();
    endtask
    task automatic serial_rx(input byte value);
        @(negedge clk);midi_rx=0;step(BIT_CYCLES);
        for(integer b=0;b<8;b++)begin @(negedge clk);midi_rx=value[b];step(BIT_CYCLES);end
        @(negedge clk);midi_rx=1;step(BIT_CYCLES);
        $fdisplay(trace,"midi_rx_wire,%0d,%0d",cycles,int'({1'b0,value}));
    endtask
    task automatic wait_tx(input integer count);
        integer limit;limit=CLOCK_HZ/100;
        while(tx_count<count && limit>0)begin step(1);limit--;end
        check(tx_count==count,"MIDI TX byte completes");
    endtask
    initial begin:suite
        byte value;integer prior;
        trace=$fopen("trace.csv","w");$fdisplay(trace,"event,cycle,value");
        if($value$plusargs("BAD_ADC=%d",bad_adc))begin end
        if($value$plusargs("MINOR=%d",minor))begin end
        $readmemh("program.mem",rom);
        requested_profile=minor==1?1:0;step(6);reset_n=1;step(2);boot();
        send(8'he1);receive(2,"major");receive(8'(minor),"minor");
        // Requested profile is cold-only, including across a warm DSP reset.
        requested_profile=2;boot();check(active_profile==(minor==1?1:0),"warm reset keeps profile");
        for(integer n=0;n<256;n++)begin
            @(negedge clk);adc_sample=8'(n);send(8'h20);receive(8'(n),"all-code direct SAR ADC");
            $fdisplay(trace,"adc_direct,%0d,%0d",cycles,n);
        end
        adc_sample=8'h35;block_capture(32'h24,1,0);
        adc_sample=8'hca;block_capture(32'h24,257,0);
        adc_sample=8'h80;block_capture(32'h2c,3,1);
        adc_sample=8'h00;block_capture(32'h99,3,0);
        adc_sample=8'hff;block_capture(32'h98,3,1);
        // Playback path still accepts input DMA without draining output mailbox.
        send(8'hd1);send(8'h40);send(8'd156);send(8'h14);send(0);send(0);wait_dma();
        @(negedge clk);aen=1;dack_n=0;iow_n=0;write_data=8'h72;#1;
        check(dma_ack && !dma_from_device && !bus_drive,"ISA playback DMA memory-to-peripheral");
        step(1);@(negedge clk);iow_n=1;dack_n=1;aen=0;
        begin integer limit;limit=CLOCK_HZ/100;
            while(dac_raw!=8'h72 && limit>0)begin step(1);limit--;end
            check(dac_raw==8'h72,"playback survives duplex extension");end
        boot();tx_monitor=1;
        send(8'h38);send(8'h90);wait_tx(1);check(tx_bytes[0]==8'h90,"MIDI write-poll byte");
        send(8'h34);step(CLOCK_HZ/10000);
        for(integer n=0;n<4;n++)begin send(8'(n==0?8'he1:n*37));wait_tx(n+2);
            check(tx_bytes[n+1]==8'(n==0?8'he1:n*37),"UART sends command-valued bytes as MIDI");end
        for(integer n=0;n<16;n++)serial_rx(8'(n*17));
        for(integer n=0;n<16;n++)begin receive(8'(n*17),"MIDI UART RX FIFO order");
            $fdisplay(trace,"midi_rx_host,%0d,%0d",cycles,n*17);end
        boot();send(8'he1);receive(2,"UART reset restores commands");receive(8'(minor),"version");
        send(8'h35);step(CLOCK_HZ/10000);serial_rx(8'hf8);
        begin integer limit;limit=CLOCK_HZ/100;
            while(!irq && limit>0)begin step(1);limit--;end
            check(irq,"MIDI interrupt UART announces input");end
        receive(8'hf8,"MIDI interrupt UART input");check(!irq,"MIDI status read acknowledges IRQ");boot();
        check(!mailbox_overrun && !opl_error,"peripherals remain intact with actual FM composition");
        $fclose(trace);$display("PASS OPL PERIPHERALS minor=%0d clock=%0d checks=%0d capture_dma=273 midi_tx=%0d midi_rx=17",minor,CLOCK_HZ,checks,tx_count);$finish;
    end
    initial begin #1000000000;$fatal(1,"peripheral suite timeout");end
endmodule
