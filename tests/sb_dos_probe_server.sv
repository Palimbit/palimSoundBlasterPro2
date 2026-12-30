// SPDX-License-Identifier: GPL-3.0-or-later
// Test-only pipe endpoint: real production MCU/bridge and private program ROM.
`timescale 1ns/1ps
module sb_dos_probe_server;
    reg clk=0;always #10 clk=~clk;
    reg reset_n=0,enabled=1,io_read=0,io_write=0;
    reg [15:0] io_addr=0;
    reg [7:0] io_wdata=0,rom_data=0;
    wire [15:0] rom_addr;
    wire [7:0] io_rdata;
    wire selected,overrun,oscillator_enable;
    reg [7:0] rom[0:4095];
    integer cycles=0;
    sb_card_mcu dut(.clk(clk),.reset_n(reset_n),.enabled(enabled),
        .io_base(16'h220),.io_addr(io_addr),.io_read(io_read),.io_write(io_write),
        .io_wdata(io_wdata),.io_selected(selected),.io_rdata(io_rdata),
        .dma_ack(1'b0),.dma_data(8'd0),.dma_from_device(1'b0),
        .adc_sample(8'h80),.midi_rx(1'b1),.rom_addr(rom_addr),.rom_data(rom_data),
        .mailbox_overrun(overrun),.oscillator_enable(oscillator_enable));
    always @(posedge clk) begin
        cycles<=cycles+1;
        if(oscillator_enable)rom_data<=rom[rom_addr[11:0]];
    end
    task automatic step(input integer n);
        repeat(n)begin @(posedge clk);#1;end
    endtask
    initial begin : server
        integer op,address,value,fields;
        reg [7:0] data;
        $readmemh("program.mem",rom);
        step(6);reset_n=1;step(140);
        $display("READY");$fflush();
        forever begin
            fields=$fscanf('h80000000,"%h %h %h",op,address,value);
            if(fields!=3)$finish;
            if(op==2)begin $display("STOP %0d",cycles);$fflush();$finish;end
            @(negedge clk);io_addr=16'(address);io_wdata=8'(value);
            if(op==0)io_read=1;else io_write=1;
            #1;data=io_rdata;
            step(1);@(negedge clk);io_read=0;io_write=0;
            // Functional harness pacing, not an8086 bus-cycle model.
            step(250);
            if(overrun)$fatal(1,"DOS probe overwrote the MCU mailbox");
            $display("R %02h %0d",data,cycles);$fflush();
        end
    end
endmodule
