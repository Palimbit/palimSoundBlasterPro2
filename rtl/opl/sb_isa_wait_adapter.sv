// SPDX-License-Identifier: GPL-3.0-or-later
// Single-clock logical ISA with IOCHRDY. Hold a CPU cycle until ready is high
// at a sampling edge. A sampled idle interval separates cycles. No CDC/5V I/O.
module sb_isa_wait_adapter(
    input wire clk,reset_n,enabled,aen,ior_n,iow_n,dack_n,
    input wire [19:0] address,
    input wire [7:0] write_data,
    input wire selected,dma_req,access_admit,access_ready,
    input wire [7:0] read_data,dma_read_data,
    output wire [15:0] io_addr,
    output wire io_read,io_write,dma_ack,dma_from_device,cancel,
    output wire [7:0] io_wdata,dma_data,bus_data,
    output wire bus_drive,iochrdy
);
    reg issued,completed,drive_hold;
    reg [7:0] read_hold;
    wire reading=!ior_n && iow_n;
    wire writing=ior_n && !iow_n;
    wire active=reading || writing;
    wire idle=ior_n && iow_n;
    wire cpu_cycle=enabled && !aen && dack_n && address[19:16]==0;
    wire dma_cycle=enabled && !dack_n;
    wire begin_cpu=reset_n && cpu_cycle && active && !issued && access_admit;
    wire finish_cpu=cpu_cycle && active && (issued || begin_cpu) && access_ready && !completed;
    wire finish_dma=dma_cycle && active && !issued && dma_req;
    assign io_addr=address[15:0];
    assign io_wdata=write_data;assign dma_data=write_data;
    assign io_read=begin_cpu && reading;assign io_write=begin_cpu && writing;
    assign dma_ack=reset_n && finish_dma;
    assign dma_from_device=reading;
    assign cancel=reset_n && idle && issued && !completed;
    assign iochrdy=!reset_n || !(cpu_cycle && active && selected && !completed) ||
        ((issued || begin_cpu) && access_ready);
    wire drive_now=reading && ((cpu_cycle && selected && finish_cpu) || (dma_cycle && finish_dma));
    assign bus_drive=reset_n && enabled && reading && (completed?drive_hold:drive_now);
    assign bus_data=completed?read_hold:dma_cycle?dma_read_data:read_data;
    always @(posedge clk)begin
        if(!reset_n || !enabled || idle)begin
            issued<=0;completed<=0;drive_hold<=0;read_hold<=8'hff;
        end else begin
            if(begin_cpu || finish_dma)issued<=1;
            if(finish_cpu || finish_dma)begin
                completed<=1;drive_hold<=drive_now;
                read_hold<=dma_cycle?dma_read_data:read_data;
            end
        end
    end
endmodule
