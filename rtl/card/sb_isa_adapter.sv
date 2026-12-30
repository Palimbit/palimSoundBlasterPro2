// SPDX-License-Identifier: GPL-3.0-or-later
// Synchronous ISA cycle adapter, not a pin/electrical/CDC implementation.
// Hold address and write data stable throughout each active IOR/IOW interval.
// AEN suppresses CPU accesses; selected DACK permits DMA with AEN asserted.
// One strobe per interval; a sampled idle interval separates transactions.
module sb_isa_adapter(
    input wire clk,reset_n,enabled,aen,ior_n,iow_n,dack_n,
    input wire [19:0] address,
    input wire [7:0] write_data,
    input wire selected,dma_req,
    input wire [7:0] read_data,dma_read_data,
    output wire [15:0] io_addr,
    output wire io_read,io_write,dma_ack,dma_from_device,
    output wire [7:0] io_wdata,dma_data,bus_data,
    output wire bus_drive
);
    reg consumed,drive_hold;
    reg [7:0] read_hold;
    wire reading=!ior_n && iow_n;
    wire writing=ior_n && !iow_n;
    wire active=reading || writing;
    wire cpu_cycle=enabled && !aen && dack_n && address[19:16]==0;
    wire dma_cycle=enabled && !dack_n;
    wire fire=reset_n && !consumed;
    assign io_addr=address[15:0];
    assign io_wdata=write_data;
    assign dma_data=write_data;
    assign io_read=fire && cpu_cycle && reading;
    assign io_write=fire && cpu_cycle && writing;
    assign dma_ack=fire && dma_cycle && active && dma_req;
    assign dma_from_device=reading;
    wire drive_now=(cpu_cycle && selected) || (dma_cycle && dma_req);
    assign bus_data=consumed?read_hold:dma_cycle?dma_read_data:read_data;
    assign bus_drive=reset_n && enabled && reading && (consumed?drive_hold:drive_now);
    always @(posedge clk)begin
        if(!reset_n || !enabled || (ior_n && iow_n))begin
            consumed<=0;drive_hold<=0;read_hold<=8'hff;
        end else if(active && !consumed)begin
            consumed<=1;drive_hold<=drive_now && reading;
            read_hold<=dma_cycle?dma_read_data:read_data;
        end
    end
endmodule
