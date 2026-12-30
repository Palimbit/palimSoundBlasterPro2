// SPDX-License-Identifier: GPL-3.0-or-later
// Stateful streaming/fast-mode tests; original stimuli, external private ROM.
`timescale 1ns/1ps
module sb_streams_tb;
    parameter integer CLOCK_HZ=50000000;
    localparam realtime HALF_NS=500000000.0/CLOCK_HZ;
    reg clk=0;always #(HALF_NS)clk=~clk;
    reg reset_n=0,enabled=1;
    reg [15:0] io_base=16'h220,io_addr=0;
    reg io_read=0,io_write=0;
    reg [7:0] io_wdata=0,dma_data=0,rom_data=0;
    reg dma_ack=0,mic_less_than_dac=1,midi_rx=1;
    wire io_selected,dma_req,irq,pcm_valid,mailbox_overrun,midi_tx,oscillator_enable;
    wire [7:0] io_rdata;
    wire [15:0] rom_addr;
    wire signed [15:0] pcm;
    reg [7:0] rom[0:4095];
    reg [7:0] payload[0:17];
    integer cycles=0,ticks=0,checks=0,case_no=-1,samples=0,trace;
    integer irq_count=0,accepted=0,irq_threshold=0,negative=0;
    bit recording=0,old_busy=0,old_drq=0,old_irq=0;
    wire busy=dut.bridge.mcu_reset || dut.p3[3] || dut.bridge.dav_dsp;
    sb_mcu #(.CLOCK_HZ(CLOCK_HZ)) dut(.*);
    task automatic row(input string kind,input integer value);
        $fdisplay(trace,"%0d,%s,%0d,%0d,%0d",case_no,kind,cycles,ticks,value);
    endtask
    always @(posedge clk)begin
        cycles<=cycles+1;
        if(oscillator_enable)begin
            ticks<=ticks+1;rom_data<=rom_addr<4096?rom[rom_addr[11:0]]:8'hff;
        end
        if(recording && !dut.rst && oscillator_enable && dut.cpu.sfr_we && dut.cpu.sfr_addr==8'h90)begin
            row("dac",int'(dut.cpu.sfr_din));samples++;
        end
        if(recording)begin
            if(busy!=old_busy)row("busy",int'(busy));
            if(dma_req!=old_drq)row("drq",int'(dma_req));
            if(irq!=old_irq)row("irq",int'(irq));
        end
        old_busy<=busy;old_drq<=dma_req;old_irq<=irq;
    end
    task automatic check(input bit ok,input string message);
        if(!ok)$fatal(1,"CHECK %s case=%0d cycles=%0d pc=%04h",message,case_no,cycles,rom_addr);
        checks++;
    endtask
    task automatic step(input integer n);repeat(n)begin @(posedge clk);#1;end endtask
    task automatic rd(input integer off,output byte value);
        @(negedge clk);io_addr=io_base+16'(off);io_read=1;#1;value=io_rdata;
        step(1);@(negedge clk);io_read=0;
    endtask
    task automatic wr(input integer off,input byte value);
        @(negedge clk);io_addr=io_base+16'(off);io_wdata=value;io_write=1;
        step(1);@(negedge clk);io_write=0;
    endtask
    task automatic send(input byte value);
        byte status;integer limit;limit=CLOCK_HZ/100;
        do begin rd(12,status);limit--;end while(status[7] && limit>0);
        check(!status[7],"host writes only when ready");row("host",int'({1'b0,value}));wr(12,value);
    endtask
    task automatic receive(input byte expected);
        byte value,status;integer limit;limit=CLOCK_HZ/100;
        do begin rd(14,status);limit--;end while(!status[7] && limit>0);
        check(status[7],"DSP response ready");rd(10,value);row("response",int'({1'b0,value}));
        check(value==expected,$sformatf("response %02h expected %02h",value,expected));
    endtask
    task automatic dsp_reset;
        recording=0;wr(6,1);row("reset_assert",1);step(CLOCK_HZ/250000);
        check(!dma_req && !irq,"DSP reset clears external DMA/IRQ");
        wr(6,0);row("reset_release",0);receive(8'haa);
    endtask
    task automatic boot;
        dsp_reset();send(8'hd1);send(8'h40);send(156);step(CLOCK_HZ/10000);
        check(!mailbox_overrun,"setup mailbox intact");
    endtask
    task automatic begin_case(input integer id,input integer threshold);
        case_no=id;boot();samples=0;irq_count=0;accepted=0;irq_threshold=threshold;
        recording=1;row("start",id);
    endtask
    task automatic service_irq;
        byte value;
        if(irq)begin
            check(accepted>=irq_threshold,"IRQ does not precede block bytes");
            irq_count++;row("irq_accepted",accepted);rd(14,value);
            check(!irq,"block IRQ acknowledged");
        end
    endtask
    task automatic grant(input byte value,input bit high_speed=0,input integer delay_cycles=0);
        byte status;integer limit,prior_samples;limit=CLOCK_HZ/100;
        while(!dma_req && limit>0)begin service_irq();step(1);limit--;end
        service_irq();check(dma_req,"DMA request arrives");
        if(high_speed)begin rd(12,status);check(status[7],"high-speed rejects commands while active");end
        if(delay_cycles>0)begin
            prior_samples=samples;row("delay_start",delay_cycles);
            repeat(delay_cycles)begin step(1);check(dma_req,"DMA request held until late acknowledgement");end
            check(samples==prior_samples,"no DAC output before late DMA data arrives");
            row("delay_end",delay_cycles);
        end
        @(negedge clk);dma_data=value;dma_ack=1;accepted++;row("ack",int'({1'b0,value}));
        step(1);@(negedge clk);dma_ack=0;
    endtask
    task automatic end_stream(input integer expected_irqs);
        integer limit;limit=CLOCK_HZ/100;
        while((irq_count<expected_irqs || !dut.p3[4]) && limit>0)begin
            service_irq();step(1);limit--;
        end
        service_irq();check(irq_count==expected_irqs,"one IRQ per completed block");
        check(dut.p3[4] && !dma_req,"final block disables DMA");
        step(CLOCK_HZ/5000);check(!irq && !dma_req,"terminated stream remains stopped");
        check(!mailbox_overrun,"stream mailbox intact");row("end",samples);recording=0;
    endtask
    task automatic start_adpcm(input byte command,input integer length);
        send(command);send(8'(length-1));send(8'((length-1)>>8));
    endtask
    initial begin : suite
        byte command,status;
        integer limit,rc;
        trace=$fopen("trace.csv","w");check(trace!=0,"trace opens");
        $fdisplay(trace,"case,event,cycle,oscillator,value");
        rc=$value$plusargs("NEGATIVE=%d",negative);
        $readmemh("program.mem",rom);$readmemh("stimulus.mem",payload);step(6);reset_n=1;
        if(negative==0)for(integer mode=0;mode<3;mode++)begin
            command=mode==0?8'h75:mode==1?8'h77:8'h17;
            // Same 18 input bytes, four different block/control arrangements.
            begin_case(mode*10,18);start_adpcm(command,18);
            for(integer j=0;j<18;j++)grant(payload[j]);end_stream(1);
            begin_case(mode*10+1,9);start_adpcm(command,9);
            for(integer j=0;j<9;j++)grant(payload[j]);end_stream(1);
            recording=1;row("continuation",samples);start_adpcm(command&8'hfe,9);
            for(integer j=9;j<18;j++)grant(payload[j]);end_stream(2);
            begin_case(mode*10+2,9);start_adpcm(command,9);
            for(integer j=0;j<18;j++)begin
                grant(payload[j]);
                if(j==2)begin row("queue_next",9);start_adpcm(command&8'hfe,9);end
            end
            end_stream(2);
            begin_case(mode*10+3,9);send(8'h48);send(8);send(0);send(command|8'h08);
            for(integer j=0;j<18;j++)begin
                grant(payload[j]);if(j==10)send(8'hda);
            end
            end_stream(2);
        end
        // TC=233 -> nominal 23 us / ~43.48 kHz. No claims about silicon limits.
        begin_case(100,16);send(8'h40);send(233);send(8'h48);send(15);send(0);send(8'h91);
        for(integer j=0;j<16;j++)grant(8'(j*13+7),1);
        end_stream(1);check(samples==16,"fast single block outputs all samples");
        send(8'he0);send(8'h69);receive(8'h96);
        begin_case(101,4);send(8'he4);send(8'h5a);send(8'h40);send(233);
        send(8'h48);send(3);send(0);send(8'h90);
        for(integer j=0;j<8;j++)grant(8'(j*17+9),1);
        limit=CLOCK_HZ/100;
        while(irq_count<2 && limit>0)begin service_irq();step(1);limit--;end
        check(irq_count==2 && samples==8,"fast auto-init completes two blocks");
        while(!dma_req && limit>0)begin step(1);limit--;end
        check(dma_req,"fast auto-init continues requesting next block");
        rd(12,status);check(status[7],"fast auto-init stays busy between blocks");
        row("pending_reset",accepted);recording=0;dsp_reset();
        // D8 is the public speaker-status command; no internal state oracle.
        send(8'hd8);
        begin byte value;limit=CLOCK_HZ/100;
            do begin rd(14,status);limit--;end while(!status[7] && limit>0);
            check(status[7],"speaker response ready");rd(10,value);row("speaker_after_fast_reset",int'({1'b0,value}));
            check(value==8'hff,"high-speed reset retains speaker");
        end
        send(8'he8);receive(8'h5a);
        // Reuse retained block size and time constant, without 48h/40h/D1h.
        case_no=102;samples=0;irq_count=0;accepted=0;irq_threshold=4;recording=1;row("start",102);
        send(8'h91);for(integer j=0;j<4;j++)grant(8'(j*17+11),1);
        end_stream(1);check(samples==4,"high-speed reset retains four-byte block size");
        dsp_reset();send(8'hd8);receive(0);
        begin_case(103,8);send(8'h40);send(233);send(8'h48);send(7);send(0);send(8'h91);
        for(integer j=0;j<8;j++)grant(8'(j*17+3),1,j==3?CLOCK_HZ/12500:0);
        end_stream(1);check(samples==8,"late DMA retains all high-speed bytes");
        check(!mailbox_overrun,"last mailbox intact");$fclose(trace);
        $display("PASS STREAM HARNESS clock=%0d cases=%0d checks=%0d",CLOCK_HZ,negative==0?16:4,checks);
        $finish;
    end
    initial begin #1000000000;$fatal(1,"stream harness timeout");end
endmodule
