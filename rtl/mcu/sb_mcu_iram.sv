// SPDX-License-Identifier: GPL-3.0-or-later
// Internal RAM of the DSP microcontroller: 128 bytes, old-data read during
// write, with cold clear and warm preservation.
module sb_mcu_iram(
    input wire clk,cold_reset_n,enable,
    input wire [6:0] address,
    input wire write_enable,
    input wire [7:0] data,
    output wire [7:0] q,
    output reg clearing
);
    // One port: the clear loop writes zero to every byte while the
    // microcontroller is held in reset, then the microcontroller reads and
    // writes at its address. A read returns the byte stored before the write
    // of the same clock.
    reg [7:0] storage[0:127];
    reg [6:0] clear_address;
    reg [7:0] read;
    // The output is zero from a cold reset until the first enabled read.
    reg read_valid;
    wire [6:0] port_address=clearing?clear_address:address;
    wire port_write=clearing || (enable && write_enable);
    wire port_read=!clearing && enable;
    always @(posedge clk) begin
        if(port_write)storage[port_address]<=clearing?8'd0:data;
        if(port_read)read<=storage[port_address];
    end
    assign q=read_valid?read:8'd0;
    always @(posedge clk) begin
        if(!cold_reset_n)begin
            clear_address<=0;clearing<=1;read_valid<=0;
        end else if(clearing)begin
            read_valid<=0;
            if(clear_address==127)clearing<=0;
            else clear_address<=clear_address+1'b1;
        end else if(enable)read_valid<=1;
    end
endmodule
