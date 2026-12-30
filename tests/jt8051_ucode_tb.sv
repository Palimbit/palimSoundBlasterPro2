// SPDX-License-Identifier: GPL-3.0-or-later
// JT8051 control unit with the packed microcode table (jt8051_ctrl) against
// the same unit with the generated 32768-row table (jt8051_ctrl_ref, made by
// tools/test_jt8051_ucode.py): the microcode word and every output must be
// equal on every clock, for random opcodes, interrupts, enables and resets.
`timescale 1ns/1ps
module jt8051_ucode_tb;
    reg clk=0;always #5 clk=~clk;
    reg rst=1,cen=0,irq=0;
    reg [7:0] ir=0;
    wire [4:0] alu_sel[2],src_sel[2],dst_sel[2];
    wire [2:0] addr_sel[2],flag_sel[2];
    wire [3:0] pc_sel[2],cond_sel[2];
    wire [1:0] code_sel[2],x_sel[2],xwr_sel[2];
    wire wr[2],sp_inc[2],sp_dec[2],x_acc[2],latch[2],irq_take[2],reti[2],instruction_end[2],next_instruction[2];
    jt8051_ctrl dut(.rst(rst),.clk(clk),.cen(cen),.ir(ir),.irq(irq),
        .alu_sel(alu_sel[0]),.src_sel(src_sel[0]),.dst_sel(dst_sel[0]),.addr_sel(addr_sel[0]),
        .pc_sel(pc_sel[0]),.cond_sel(cond_sel[0]),.flag_sel(flag_sel[0]),.code_sel(code_sel[0]),
        .x_sel(x_sel[0]),.wr(wr[0]),.sp_inc(sp_inc[0]),.sp_dec(sp_dec[0]),.x_acc(x_acc[0]),
        .xwr_sel(xwr_sel[0]),.latch(latch[0]),.irq_take(irq_take[0]),.reti(reti[0]),
        .instruction_end(instruction_end[0]),.next_instruction(next_instruction[0]));
    jt8051_ctrl_ref expected(.rst(rst),.clk(clk),.cen(cen),.ir(ir),.irq(irq),
        .alu_sel(alu_sel[1]),.src_sel(src_sel[1]),.dst_sel(dst_sel[1]),.addr_sel(addr_sel[1]),
        .pc_sel(pc_sel[1]),.cond_sel(cond_sel[1]),.flag_sel(flag_sel[1]),.code_sel(code_sel[1]),
        .x_sel(x_sel[1]),.wr(wr[1]),.sp_inc(sp_inc[1]),.sp_dec(sp_dec[1]),.x_acc(x_acc[1]),
        .xwr_sel(xwr_sel[1]),.latch(latch[1]),.irq_take(irq_take[1]),.reti(reti[1]),
        .instruction_end(instruction_end[1]),.next_instruction(next_instruction[1]));
    wire [43:0] outputs[2];
    for(genvar g=0;g<2;g++)begin:pack
        assign outputs[g]={alu_sel[g],src_sel[g],dst_sel[g],addr_sel[g],pc_sel[g],cond_sel[g],flag_sel[g],
            code_sel[g],x_sel[g],xwr_sel[g],wr[g],sp_inc[g],sp_dec[g],x_acc[g],latch[g],irq_take[g],reti[g],
            instruction_end[g],next_instruction[g]};
    end
    integer clocks=0,interrupts=0,resets=0,opcodes=0,enables=0;
    reg entered[256];
    // 0: an enable every clock; 1: at random; 2: one in six, as at 72 MHz.
    integer pattern=0,phase=0;
    initial begin
        for(integer i=0;i<256;i++)entered[i]=0;
        repeat(3)@(posedge clk);
        for(integer n=0;n<1200000;n++)begin
            @(negedge clk);
            if(n%400000==0)pattern=n/400000;
            phase=(phase+1)%6;
            rst=n<2 || $urandom_range(0,19999)==0;
            cen=pattern==0 || (pattern==1?$urandom_range(0,1)==1:phase==0);
            ir=8'($urandom);
            // A level held for a random stretch: the unit drops a request
            // that is withdrawn before the instruction ends.
            if($urandom_range(0,39)==0)irq=!irq;
            if(rst)resets++;
            else if(cen)begin
                enables++;
                // The expected unit's own choice of the next microcode address.
                if(expected.ni && !expected.jsr_en)begin
                    if(expected.irq_take)interrupts++;
                    else if(!entered[ir])begin entered[ir]=1;opcodes++;end
                end
            end
            @(posedge clk);#1;
            clocks++;
            if(dut.ucode_data!==expected.ucode_data)begin
                $display("CHECK microcode word differs at clock %0d: uaddr %04x, %012x, expected %012x",
                    clocks,expected.uaddr,dut.ucode_data,expected.ucode_data);
                $fatal(1,"microcode word differs");
            end
            if(outputs[0]!==outputs[1])$fatal(1,"CHECK outputs differ at clock %0d",clocks);
        end
        if(opcodes!=256)$fatal(1,"CHECK only %0d opcodes entered",opcodes);
        if(interrupts<1000 || resets<20)$fatal(1,"CHECK too few interrupts (%0d) or resets (%0d)",interrupts,resets);
        $display("PASS JT8051 UCODE clocks=%0d enables=%0d opcodes=%0d interrupts=%0d resets=%0d",
            clocks,enables,opcodes,interrupts,resets);
        $finish;
    end
endmodule
