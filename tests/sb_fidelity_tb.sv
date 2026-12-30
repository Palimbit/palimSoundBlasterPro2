// SPDX-License-Identifier: GPL-3.0-or-later
// Observational harness. No command decoding or firmware-derived oracle here.
`timescale 1ns/1ps
module sb_fidelity_tb;
    parameter integer CLOCK_HZ=50000000;
    localparam realtime HALF_NS=500000000.0/CLOCK_HZ;
    reg clk=0; always #(HALF_NS) clk=~clk;
    reg reset_n=0,enabled=1;
    reg [15:0] io_base=16'h220,io_addr=0;
    reg io_read=0,io_write=0;
    reg [7:0] io_wdata=0,dma_data=0,rom_data=0;
    reg dma_ack=0,mic_less_than_dac=1,midi_rx=1;
    wire io_selected,dma_req,irq,pcm_valid,mailbox_overrun,midi_tx,oscillator_enable;
    wire [7:0] io_rdata;
    wire [15:0] rom_addr;
    wire signed [15:0] pcm;
    reg [7:0] rom[0:4095],payload[0:4095];
    integer cycles=0,ticks=0,checks=0,case_no=-1,samples=0,trace,negative=0;
    bit recording=0,old_busy=0,old_drq=0,old_irq=0;
    wire busy=dut.bridge.mcu_reset || dut.p3[3] || dut.bridge.dav_dsp;
    sb_mcu #(.CLOCK_HZ(CLOCK_HZ)) dut(.*);
    task automatic event_row(input string kind,input integer value);
        $fdisplay(trace,"%0d,%s,%0d,%0d,%0d",case_no,kind,cycles,ticks,value);
    endtask
    always @(posedge clk) begin
        cycles<=cycles+1;
        if(oscillator_enable) begin
            ticks<=ticks+1;
            rom_data<=rom_addr<4096 ? rom[rom_addr[11:0]] : 8'hff;
        end
        // Observe actual port writes, including repeated values. pcm_valid is
        // intentionally a change indication and cannot count held samples.
        if(recording && !dut.rst && oscillator_enable && dut.cpu.sfr_we && dut.cpu.sfr_addr==8'h90) begin
            event_row("dac",int'(dut.cpu.sfr_din)); samples++;
        end
        if(recording) begin
            if(busy!=old_busy) event_row("busy",int'(busy));
            if(dma_req!=old_drq) event_row("drq",int'(dma_req));
            if(irq!=old_irq) event_row("irq",int'(irq));
        end
        old_busy<=busy;old_drq<=dma_req;old_irq<=irq;
    end
    task automatic check(input bit ok,input string message);
        if(!ok) $fatal(1,"CHECK %s case=%0d cycles=%0d pc=%04h",message,case_no,cycles,rom_addr);
        checks++;
    endtask
    task automatic step(input integer n); repeat(n) begin @(posedge clk);#1;end endtask
    task automatic rd(input integer off,output byte value);
        @(negedge clk);io_addr=io_base+16'(off);io_read=1;#1;value=io_rdata;
        step(1);@(negedge clk);io_read=0;
    endtask
    task automatic wr(input integer off,input byte value);
        @(negedge clk);io_addr=io_base+16'(off);io_wdata=value;io_write=1;
        step(1);@(negedge clk);io_write=0;
    endtask
    task automatic send(input byte value);
        byte status;integer limit;limit=CLOCK_HZ/5;
        do begin rd(12,status);limit--;end while(status[7] && limit>0);
        check(!status[7],"write ready");event_row("host",int'({1'b0,value}));wr(12,value);
    endtask
    task automatic boot;
        byte status,value;integer limit;
        recording=0;wr(6,1);event_row("reset_assert",1);
        step(CLOCK_HZ/250000);wr(6,0);event_row("reset_release",0);
        limit=CLOCK_HZ/100;
        do begin rd(14,status);limit--;end while(!status[7] && limit>0);
        check(status[7],"reset response ready");rd(10,value);check(value==8'haa,"reset AA");
        event_row("reset_aa",int'({1'b0,value}));
        send(8'hd1);send(8'h40);send(8'd156); // nominal 100 us sample interval
        step(CLOCK_HZ/10000);
        check(!mailbox_overrun,"reset/setup mailbox");
    endtask
    task automatic grant(input byte value);
        integer limit;limit=CLOCK_HZ/100;
        while(!dma_req && limit>0) begin step(1);limit--;end
        check(dma_req,"DMA request arrives");check(!irq,"no early block IRQ");
        @(negedge clk);dma_data=value;dma_ack=1;event_row("ack",int'({1'b0,value}));step(1);
        @(negedge clk);dma_ack=0;
    endtask
    task automatic finish_block;
        integer limit;byte value;limit=CLOCK_HZ/100;
        while(!irq && limit>0) begin step(1);limit--;end
        check(irq,"final IRQ arrives");check(!dma_req,"DMA disabled at final IRQ");
        step(CLOCK_HZ/5000);check(irq,"IRQ retained");rd(14,value);check(!irq,"status acknowledges IRQ");
    endtask
    initial begin : suite
        integer input_file,count,command,factor,rc,n,total_cases;
        byte value;
        trace=$fopen("trace.csv","w");check(trace!=0,"trace opens");
        $fdisplay(trace,"case,event,cycle,oscillator,value");
        rc=$value$plusargs("NEGATIVE=%d",negative);
        $readmemh("program.mem",rom);
        step(6);reset_n=1;
        input_file=$fopen("stimulus.txt","r");check(input_file!=0,"stimulus opens");
        rc=$fscanf(input_file,"%d",total_cases);check(rc==1,"case count");
        if(negative==1) total_cases=1;
        for(n=0;n<total_cases;n++) begin
            case_no=n;
            rc=$fscanf(input_file,"%d %d %d",command,count,factor);check(rc==3,"case header");
            check(count>1 && count<=4096,"payload size");
            for(integer j=0;j<count;j++) begin
                rc=$fscanf(input_file,"%h",value);check(rc==1,"payload byte");payload[j]=value;
            end
            boot();samples=0;recording=1;event_row("start",command);
            send(8'(command));send(8'(count-1));send(8'((count-1)>>8));
            for(integer j=0;j<count;j++) begin
                value=payload[j];
                if(negative==1 && command==8'h75 && j>0) value={value[3:0],value[7:4]};
                grant(value);
            end
            finish_block();recording=0;
            check(samples==1+(count-1)*factor,"ADPCM output count including repeated samples");
            check(!mailbox_overrun,"ADPCM mailbox intact");
            event_row("end",samples);
        end
        // Pause/resume a PCM block before the first timer DMA request.
        case_no=100;boot();samples=0;recording=1;event_row("start",32'h14);
        send(8'h14);send(3);send(0);send(8'hd0);step(CLOCK_HZ/1000);
        check(!dma_req && !irq && samples==0,"D0 pauses without transferring bytes");
        event_row("paused",samples);send(8'hd4);
        grant(8'h21);grant(8'h65);grant(8'ha9);grant(8'hed);finish_block();
        check(samples==4,"D4 resumes complete PCM block");recording=0;
        // Exit auto-init during a block: complete it, then remain stopped.
        case_no=101;boot();samples=0;recording=1;event_row("start",32'h1c);
        send(8'h48);send(3);send(0);send(8'h1c);grant(8'h20);
        send(8'hda);grant(8'h60);grant(8'ha0);grant(8'he0);finish_block();
        step(CLOCK_HZ/1000);check(!dma_req && !irq && samples==4,"DA exits after current auto-init block");
        recording=0;check(!mailbox_overrun,"control mailbox intact");
        $fclose(trace);$fclose(input_file);
        $display("PASS FIDELITY HARNESS clock=%0d cases=%0d checks=%0d",CLOCK_HZ,total_cases+2,checks);
        $finish;
    end
    initial begin #10000000000;$fatal(1,"fidelity timeout");end
endmodule
