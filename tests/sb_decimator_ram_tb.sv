// SPDX-License-Identifier: GPL-3.0-or-later
// Compare the inferred RAM contract with Intel's installed functional model.
`timescale 1ns/1ps
module sb_decimator_ram_case #(parameter integer ADDRESS_BITS=7,parameter FAMILY="Cyclone IV E",parameter bit REGISTERED_OUTPUT=0)(
    input wire clk,output reg done=0
);
    localparam integer DEPTH=1<<ADDRESS_BITS;
    reg wren=0,rden=0;
    reg [ADDRESS_BITS-1:0] write_address=0,read_address=0;
    reg [31:0] data=0,reference_q=0;
    reg [31:0] reference_memory[0:DEPTH-1];
    wire [31:0] vendor_q;
    altsyncram #(.operation_mode("DUAL_PORT"),.width_a(32),.width_b(32),.widthad_a(ADDRESS_BITS),.widthad_b(ADDRESS_BITS),
        .numwords_a(DEPTH),.numwords_b(DEPTH),.address_reg_b(FAMILY=="Cyclone IV E"?"CLOCK1":"CLOCK0"),.rdcontrol_reg_b(FAMILY=="Cyclone IV E"?"CLOCK1":"CLOCK0"),
        .outdata_reg_b(REGISTERED_OUTPUT?(FAMILY=="Cyclone IV E"?"CLOCK1":"CLOCK0"):"UNREGISTERED"),.read_during_write_mode_mixed_ports("DONT_CARE"),
        .init_file("UNUSED"),.intended_device_family(FAMILY)) vendor(
        .clock0(clk),.clock1(clk),.clocken0(1'b1),.clocken1(1'b1),.clocken2(1'b1),.clocken3(1'b1),
        .aclr0(1'b0),.aclr1(1'b0),.address_a(write_address),.address_b(read_address),.data_a(data),.data_b(32'd0),
        .wren_a(wren),.wren_b(1'b0),.rden_a(1'b0),.rden_b(rden),.byteena_a(1'b1),.byteena_b(1'b1),
        .addressstall_a(1'b0),.addressstall_b(1'b0),.q_a(),.q_b(vendor_q),.eccstatus());
    always @(posedge clk)begin
        if(wren)reference_memory[write_address]<=data;
        if(rden)reference_q<=reference_memory[read_address];
    end
    initial begin
        // Initialization is deliberately not relied on: every address is written.
        for(integer k=0;k<DEPTH;k++)begin
            @(negedge clk);wren=1;rden=0;write_address=ADDRESS_BITS'(k);data=32'h8f12345d ^ (32'(k)*32'd65537);
        end
        for(integer k=0;k<8192;k++)begin
            @(negedge clk);wren=k%4!=0;rden=k%3!=0;
            write_address=ADDRESS_BITS'(k);read_address=ADDRESS_BITS'(k*17+3);
            if(write_address==read_address)read_address=read_address ^ 1'b1;
            data=32'h1234abcd ^ (32'(k)*32'd1048583);
            @(posedge clk);#5;
            if(rden && vendor_q!==reference_q)$fatal(1,"vendor RAM one-edge read equivalence");
        end
        @(negedge clk);wren=0;rden=0;done=1;
    end
endmodule
module sb_decimator_ram_tb;
    parameter bit REGISTERED_OUTPUT=0;
    reg clk=0;always #10 clk=~clk;
    wire [5:0] done;
    for(genvar a=0;a<3;a++)begin:cases
        sb_decimator_ram_case #(.ADDRESS_BITS(a+7),.FAMILY("Cyclone IV E"),.REGISTERED_OUTPUT(REGISTERED_OUTPUT)) civ(clk,done[a]);
        sb_decimator_ram_case #(.ADDRESS_BITS(a+7),.FAMILY("Cyclone V"),.REGISTERED_OUTPUT(REGISTERED_OUTPUT)) cv(clk,done[a+3]);
    end
    initial begin wait(&done);$display("PASS INTEL RAM MODEL: six family/depth configurations, one-edge reads, distinct addresses");$finish;end
    initial begin #1000000;$fatal(1,"vendor RAM timeout");end
endmodule
