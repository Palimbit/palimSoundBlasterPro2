// SPDX-License-Identifier: GPL-3.0-or-later
`timescale 1ns/1ps
module sb_dsp_tb;
    parameter integer CLOCK_HZ=50000000;
    localparam realtime HALF_NS=500000000.0/CLOCK_HZ;
    reg clk=0; always #(HALF_NS) clk=~clk;
    reg reset_n=0,enabled=1;
    reg [15:0] io_base=16'h220,io_addr=0;
    reg io_read=0,io_write=0,dma_ack=0;
    reg [7:0] io_wdata=0,dma_data=0;
    wire selected,dma_req,irq,pcm_valid,unsupported,underrun;
    wire [7:0] io_rdata;
    wire signed [15:0] pcm;
    sb_dsp #(.CLOCK_HZ(CLOCK_HZ)) dut(.*,.io_selected(selected));
    integer cycles=0,checks=0,samples=0;
    always @(posedge clk) begin cycles<=cycles+1; if(pcm_valid)samples<=samples+1; end
    task automatic check(input bit ok,input string message);
        if(!ok)$fatal(1,"CHECK %s at cycle %0d",message,cycles);
        checks++;
    endtask
    task automatic step(input integer n);
        repeat(n) begin @(posedge clk); #1; end
    endtask
    task automatic write_port(input integer offset,input byte value);
        @(negedge clk); io_addr=io_base+16'(offset); io_wdata=value; io_write=1;
        step(1); @(negedge clk); io_write=0;
    endtask
    task automatic cmd(input byte value); write_port(12,value); endtask
    task automatic read_port(input integer offset,output byte value);
        @(negedge clk); io_addr=io_base+16'(offset); io_read=1; #1; value=io_rdata;
        step(1); @(negedge clk); io_read=0;
    endtask
    task automatic read_expect(input integer offset,input byte expected);
        byte value; read_port(offset,value);
        check(value==expected,$sformatf("port %0h got %0h expected %0h",offset,value,expected));
    endtask
    task automatic reset_dsp;
        write_port(6,1); step((CLOCK_HZ/1000000)*3+1);
        check(!dma_req && !irq && pcm==0,"DSP held reset silences and clears DMA/IRQ");
        read_expect(12,8'hff); read_expect(14,8'h7f);
        write_port(6,0); read_expect(14,8'hff); read_expect(10,8'haa);
        read_expect(14,8'h7f); read_expect(12,8'h7f);
    endtask
    task automatic start_dma(input integer length,input byte tc);
        cmd(8'h40); cmd(tc); cmd(8'h14); cmd(8'(length-1)); cmd(8'((length-1)>>8));
    endtask
    task automatic wait_dma;
        integer limit; limit=CLOCK_HZ/1000000*300+300;
        while(!dma_req && limit>0)begin step(1); limit--; end
        check(dma_req,"DMA request arrives before timeout");
    endtask
    task automatic grant(input byte value);
        @(negedge clk); dma_data=value; dma_ack=1;
        step(1); check(pcm_valid,"accepted DMA produces PCM valid");
        @(negedge clk); dma_ack=0;
    endtask
    initial begin : suite
        integer t0,t1,before_samples,low_limit,high_limit;
        byte value;
        step(4); reset_n=1; step(2);
        read_expect(14,8'h7f); // Board reset alone does not fabricate AA.
        write_port(6,0); read_expect(14,8'h7f);
        reset_dsp();
        cmd(8'he1); read_expect(12,8'hff);
        cmd(8'h10); // A write against busy must not become a command.
        read_expect(10,1); read_expect(14,8'hff); read_expect(10,5);
        read_expect(10,8'hff); read_expect(14,8'h7f);
        cmd(8'he0); cmd(8'h69); read_expect(10,8'h96);
        cmd(8'hd1); cmd(8'h10); cmd(8'h00); check(pcm==-32768,"unsigned zero maps negative full scale");
        cmd(8'h10); cmd(8'h80); check(pcm==0,"unsigned midpoint is silence");
        cmd(8'h10); cmd(8'hff); check(pcm==32512,"unsigned FF maps positive full scale");
        cmd(8'hd3); check(pcm==0,"speaker mute");
        cmd(8'hd1); check(pcm==32512,"speaker unmute retains DAC");

        // First request must be after one complete period (integer us phase +/- one us).
        start_dma(3,8'd211); t0=cycles;
        wait_dma(); t1=cycles;
        check(t1-t0>=(CLOCK_HZ/1000000)*43,"first request is paced, not immediate");
        grant(8'h00); check(pcm==-32768 && !irq,"first byte exact and no premature IRQ");
        wait_dma(); t0=cycles;
        low_limit=integer'(64'(CLOCK_HZ)*45/1000000)-1; high_limit=low_limit+2;
        check(t0-t1>=low_limit && t0-t1<=high_limit,"TC=211 sample interval 45 us");
        grant(8'h80); check(pcm==0 && !irq,"middle DMA byte");
        wait_dma(); t1=cycles;
        check(t1-t0>=low_limit && t1-t0<=high_limit,"rational clock interval stable");
        grant(8'hff); check(irq && !dma_req && pcm==32512,"N-minus-one length and completion IRQ");
        read_expect(10,8'hff); check(irq,"reading data does not acknowledge IRQ");
        step(10); check(irq,"IRQ stays latched");
        read_port(14,value); check(!irq,"status read acknowledges IRQ");

        start_dma(1,255); wait_dma();
        cmd(8'hd0); check(!dma_req,"pause suppresses pending request");
        before_samples=samples;
        @(negedge clk); dma_ack=1; dma_data=8'h12;
        step(200); check(samples==before_samples && !irq,"paused DMA ignores acknowledgements");
        @(negedge clk); dma_ack=0;
        cmd(8'hd4); wait_dma(); grant(8'h90); check(irq && pcm==4096,"continue preserves pending byte");
        read_port(14,value);

        // Control/ack collision must obey the *visible* DMA handshake.
        start_dma(1,255); wait_dma();
        @(negedge clk); io_addr=io_base+12; io_wdata=8'hd0; io_write=1;
        dma_ack=1; dma_data=8'h01; #1;
        check(!dma_req,"pause withdraws request before coincident acceptance");
        step(1); check(!pcm_valid && !irq,"pause/ack collision consumes no byte");
        @(negedge clk); io_write=0; dma_ack=0;
        cmd(8'hd4); wait_dma();
        @(negedge clk);io_addr=io_base+14;io_read=1;dma_ack=1;dma_data=8'h82;
        step(1);check(irq && pcm==512,"completion wins simultaneous IRQ acknowledgement");
        @(negedge clk);io_read=0;dma_ack=0;
        read_port(14,value);check(!irq,"subsequent status read clears completion");

        // A tardy memory controller must not consume more bytes than it supplies.
        start_dma(2,255); wait_dma(); step(CLOCK_HZ/1000000*5+10);
        check(dma_req && underrun && !irq,"late DMA is held and diagnosed");
        grant(8'h33); check(!irq,"late first byte does not finish block");
        wait_dma(); grant(8'h55); check(irq,"late second byte completes block");
        reset_dsp(); check(!underrun,"reset clears sticky underrun");

        // Both ends of 16-bit N-minus-one; no wrap from FFFF to zero.
        cmd(8'hd1); start_dma(65536,255);
        for(integer n=0;n<65536;n++)begin
            wait_dma(); grant(8'(n));
            if(n<65535)check(!irq,"65536-byte block has no early interrupt");
        end
        check(irq && !dma_req,"FFFF length consumes 65536 bytes exactly");
        read_port(14,value);
        // Silence uses timer, never DMA, and fires its own IRQ.
        cmd(8'h80); cmd(1); cmd(0); check(!dma_req && !irq,"silence starts without DMA");
        step(CLOCK_HZ/1000000*3+10);
        check(irq && pcm==0 && !dma_req,"two-sample silence completion");
        reset_dsp();
        // TC=0 means 256 us, including the ninth counter bit.
        start_dma(1,0); t0=cycles; wait_dma(); t1=cycles;
        check(t1-t0>=CLOCK_HZ/1000000*254,"TC zero retains 256-us period");
        grant(8'h81); read_port(14,value);

        // Reset aborts parameter parsing, active DMA, IRQ and stale responses.
        cmd(8'h14); cmd(8'hff); reset_dsp();
        cmd(8'he1); reset_dsp();
        cmd(8'hd1); start_dma(4,255); wait_dma(); reset_dsp();
        cmd(8'h1c); check(unsupported,"unsupported command visible in diagnostic output");
        reset_dsp(); check(!unsupported,"reset clears unsupported flag");
        io_base=16'h240; reset_dsp();
        @(negedge clk); io_addr=16'h22c; #1; check(!selected,"old base no longer selected");
        io_addr=16'h388; #1; check(!selected,"OPL2 port belongs to existing synthesizer");
        io_addr=16'h244; #1; check(!selected,"mixer not claimed");
        enabled=0; step(2); check(!dma_req && !irq && pcm==0,"disable aborts card");
        read_expect(14,8'hff); enabled=1; step(2); reset_dsp();
        $display("PASS DSP clock=%0d checks=%0d samples=%0d",CLOCK_HZ,checks,samples);
        $finish;
    end
    initial begin #200000000; $fatal(1,"suite timeout"); end
endmodule
