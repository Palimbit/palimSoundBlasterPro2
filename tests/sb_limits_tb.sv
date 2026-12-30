// SPDX-License-Identifier: GPL-3.0-or-later
// Private ROM evaluation: length boundaries, requested rates, late DMA, IRQ race.
`timescale 1ns/1ps
module sb_limits_tb;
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
    integer cycles=0,ticks=0,checks=0,case_no=-1,trace,samples=0,accepted=0;
    integer command=0,length=0,time_constant=0,delay_index=0,delay_us=0,race=0;
    integer filter_case=-1,bad_length=0;
    bit recording=0,old_irq=0;
    sb_mcu #(.CLOCK_HZ(CLOCK_HZ)) dut(.*);
    function automatic byte stimulus(input integer index);
        if(command==32'h75 || command==32'h77 || command==32'h17)
            return index==0?8'h80:8'h12;
        return 8'((index*73+(index>>8)*11)^32'h5a);
    endfunction
    task automatic row(input string event_name,input integer value);
        $fdisplay(trace,"%0d,%s,%0d,%0d,%0d",case_no,event_name,cycles,ticks,value);
    endtask
    task automatic check(input bit ok,input string message);
        if(!ok)$fatal(1,"CHECK %s case=%0d accepted=%0d samples=%0d pc=%04h",message,case_no,accepted,samples,rom_addr);
        checks++;
    endtask
    always @(posedge clk)begin
        cycles<=cycles+1;
        if(oscillator_enable)begin
            ticks<=ticks+1;rom_data<=rom_addr<4096?rom[rom_addr[11:0]]:8'hff;
        end
        if(recording && !dut.rst && oscillator_enable && dut.cpu.sfr_we && dut.cpu.sfr_addr==8'h90)begin
            if(command==32'h14 || command==32'h91)begin
                check(samples<accepted,"DAC never precedes accepted DMA data");
                check(dut.cpu.sfr_din==stimulus(samples),"every PCM sample matches its accepted DMA byte");
            end
            row("dac",int'(dut.cpu.sfr_din));samples++;
        end
        if(recording && irq!=old_irq)begin
            row("irq",int'(irq));
            if(irq)check(accepted==length,"IRQ never precedes requested byte count");
        end
        old_irq<=irq;
    end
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
        check(!status[7],"host writes only when ready");wr(12,value);
    endtask
    task automatic boot;
        byte status,value;integer limit;
        recording=0;wr(6,1);step(CLOCK_HZ/250000);wr(6,0);
        limit=CLOCK_HZ/100;
        do begin rd(14,status);limit--;end while(!status[7] && limit>0);
        check(status[7],"reset response ready");rd(10,value);check(value==8'haa,"reset AA");
        send(8'hd1);send(8'h40);send(8'(time_constant));step(CLOCK_HZ/10000);
        check(!mailbox_overrun,"setup mailbox intact");
    endtask
    task automatic grant(input integer index);
        integer limit,prior_samples,wait_cycles;limit=CLOCK_HZ/100;
        while(!dma_req && limit>0)begin step(1);limit--;end
        check(dma_req,"DMA request arrives");check(!irq,"no premature IRQ before grant");
        if(index==delay_index && delay_us>0)begin
            prior_samples=samples;wait_cycles=int'((64'(CLOCK_HZ)*delay_us+999999)/1000000);row("delay_start",wait_cycles);
            repeat(wait_cycles)begin step(1);check(dma_req,"late DMA request remains asserted");end
            check(samples==prior_samples,"late DMA produces no speculative sample");row("delay_end",wait_cycles);
        end
        @(negedge clk);dma_data=stimulus(index);dma_ack=1;accepted++;row("ack",int'({1'b0,dma_data}));
        step(1);@(negedge clk);dma_ack=0;
    endtask
    task automatic race_ack;
        integer limit;limit=CLOCK_HZ/100;
        do begin @(negedge clk);limit--;end
            while(!(!dut.bridge.irequest_old && dut.p3[2]) && limit>0);
        check(limit>0,"new IREQUEST edge available for collision");
        check(!irq,"collision scheduled before IRQ latch update");
        io_addr=io_base+16'he;io_read=1;row("irq_race",1);step(1);
        check(irq,"new IRQ survives simultaneous status acknowledgement");
        @(negedge clk);io_read=0;
    endtask
    task automatic finish_case;
        integer limit,factor,expected;byte value;
        if(race!=0)race_ack();
        limit=CLOCK_HZ/100;
        while(!irq && limit>0)begin step(1);limit--;end
        check(irq,"completion arrives at specified byte count");
        step(CLOCK_HZ/100000); // allow firmware to finish its output-disable sequence
        check(!dma_req,"completed single block disables DMA");
        factor=(command==32'h75) ? 2 : (command==32'h77) ? 3 : 4;
        expected=(command==32'h14 || command==32'h91)?length:1+(length-1)*factor;
        check(samples==expected,"exact output sample count");
        check(accepted==length,"exact DMA byte count");
        step(CLOCK_HZ/100000);check(irq,"IRQ retained until read");rd(14,value);
        check(!irq,"status read acknowledges IRQ");
        // Stray acknowledgement outside a request must not create activity.
        @(negedge clk);dma_ack=1;dma_data=8'ha5;step(1);@(negedge clk);dma_ack=0;
        step(CLOCK_HZ/10000);
        check(samples==expected && !irq && !dma_req,"completed block ignores stray DMA acknowledgement");
        check(!mailbox_overrun,"stream mailbox intact");row("end",samples);recording=0;
        $display("CASE PASS id=%0d command=%02h length=%0d tc=%0d samples=%0d",case_no,command,length,time_constant,samples);
    endtask
    initial begin : suite
        integer cases,input_file,rc,executed,wire_length;
        executed=0;
        trace=$fopen("trace.csv","w");check(trace!=0,"trace opens");
        $fdisplay(trace,"case,event,cycle,oscillator,value");
        rc=$value$plusargs("FILTER=%d",filter_case);rc=$value$plusargs("BAD_LENGTH=%d",bad_length);
        $readmemh("program.mem",rom);step(6);reset_n=1;
        input_file=$fopen("cases.txt","r");check(input_file!=0,"case plan opens");
        rc=$fscanf(input_file,"%d",cases);check(rc==1,"case count readable");
        repeat(cases)begin
            rc=$fscanf(input_file,"%d %d %d %d %d %d %d",case_no,command,length,time_constant,delay_index,delay_us,race);
            check(rc==7,"case header readable");
            if(filter_case<0 || case_no==filter_case)begin
                boot();samples=0;accepted=0;recording=1;row("start",length);
                wire_length=length-1+(bad_length!=0?1:0);
                if(command==32'h91)begin send(8'h48);send(8'(wire_length));send(8'(wire_length>>8));send(8'h91);end
                else begin send(8'(command));send(8'(wire_length));send(8'(wire_length>>8));end
                for(integer j=0;j<length;j++)grant(j);
                finish_case();executed++;
            end
        end
        check(executed>0,"at least one selected case");$fclose(trace);$fclose(input_file);
        $display("PASS LIMITS clock=%0d cases=%0d checks=%0d",CLOCK_HZ,executed,checks);$finish;
    end
    initial begin #30000000000;$fatal(1,"limits harness timeout");end
endmodule
