// SPDX-License-Identifier: GPL-3.0-or-later
`timescale 1ns/1ps
// A synthetic NOP input, independent of both private DSP firmware images.
module sb_mcu_cen_tb;
    reg clk=0;always #10 clk=~clk;
    reg reset_n=0,enabled=1,io_write=0;
    reg [7:0] io_wdata=0;
    sb_card_mcu dut(.clk(clk),.reset_n(reset_n),.enabled(enabled),
        .io_base(16'h220),.io_addr(16'h226),.io_read(1'b0),.io_write(io_write),.io_wdata(io_wdata),
        .dma_ack(1'b0),.dma_data(8'd0),.dma_from_device(1'b0),.adc_sample(8'h80),
        .midi_rx(1'b1),.rom_data(8'h00));
    integer cycle=0,last_tick=-1,ticks=0,minimum=100,maximum=0;
    always @(posedge clk)begin
        cycle++;
        if(dut.rst)last_tick=-1;
        else if(dut.cen)begin
            if(last_tick>=0)begin
                if(cycle-last_tick<4 || cycle-last_tick>5)$fatal(1,"MCU cen spacing");
                if(cycle-last_tick<minimum)minimum=cycle-last_tick;
                if(cycle-last_tick>maximum)maximum=cycle-last_tick;
            end
            last_tick=cycle;ticks++;
        end
    end
    task dsp_reset(input bit asserted);
        begin @(negedge clk);io_wdata={7'd0,asserted};io_write=1;
            @(negedge clk);io_write=0;end
    endtask
    initial begin
        repeat(5)@(negedge clk);reset_n=1;dsp_reset(0);
        repeat(6000)@(negedge clk);
        dsp_reset(1);repeat(20)@(negedge clk);dsp_reset(0);
        repeat(6000)@(negedge clk);
        if(ticks<2700 || minimum!=4 || maximum!=5)$fatal(1,"MCU cen coverage");
        $display("PASS MCU CEN ticks=%0d min=%0d max=%0d warm_reset=1",ticks,minimum,maximum);$finish;
    end
    initial begin #1000000;$fatal(1,"MCU cen timeout");end
endmodule
