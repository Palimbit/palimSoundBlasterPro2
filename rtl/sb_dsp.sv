// SPDX-License-Identifier: GPL-3.0-or-later
// Authored command-level SB PCM subset. No ROM or third-party HDL.
module sb_dsp #(
    parameter integer CLOCK_HZ = 50000000
)(
    input  wire clk, reset_n, enabled,
    input  wire [15:0] io_base,
    // One transaction per asserted strobe per clock. Read data is combinational.
    input  wire io_read, io_write,
    input  wire [15:0] io_addr,
    input  wire [7:0] io_wdata,
    output wire io_selected,
    output reg [7:0] io_rdata,
    output wire dma_req,
    input  wire dma_ack,
    input  wire [7:0] dma_data,
    output reg irq,
    output wire signed [15:0] pcm,
    output reg pcm_valid,
    output reg unsupported, underrun
);
    wire addr_reset = io_addr == io_base + 16'h0006;
    wire addr_data  = io_addr == io_base + 16'h000a;
    wire addr_cmd   = io_addr == io_base + 16'h000c;
    wire addr_stat  = io_addr == io_base + 16'h000e;
    assign io_selected = enabled && (addr_reset || addr_data || addr_cmd || addr_stat);
    wire wr = io_selected && io_write && !io_read;
    wire rd = io_selected && io_read && !io_write;
    reg reset_held;
    reg [7:0] response0, response1;
    reg [1:0] responses;
    reg [1:0] parser;
    reg [7:0] command, arg_low, time_constant, dac;
    reg speaker, playing, paused, silence_mode;
    reg request;
    reg [16:0] remaining;
    reg [8:0] sample_count;
    // Rational 1 MHz enable, including non-integer-MHz system clocks.
    reg [31:0] phase;
    wire us_tick = phase >= CLOCK_HZ - 1000000;
    wire [8:0] period_us = 9'd256 - {1'b0, time_constant};
    wire command_busy = reset_held || responses != 0;
    wire cmd_write = wr && addr_cmd && !command_busy;
    wire control_pause = cmd_write && parser == 0 &&
        (io_wdata == 8'hd0 || io_wdata == 8'hd1 || io_wdata == 8'hd3);
    // New blocks replace an active block explicitly; no DSP shadow queue yet.
    wire start_block = cmd_write && parser == 2;
    wire dma_accept = dma_req && dma_ack;
    assign dma_req = reset_n && enabled && !reset_held && playing &&
                     !silence_mode && !paused && request && !control_pause && !start_block;
    assign pcm = (!reset_n || !enabled || reset_held || !speaker) ? 16'sd0 :
                 $signed({dac ^ 8'h80, 8'h00});

    always @* begin
        io_rdata = 8'hff;
        if (io_selected) begin
            if (addr_data && responses != 0) io_rdata = response0;
            if (addr_cmd) io_rdata = {command_busy, 7'h7f};
            if (addr_stat) io_rdata = {responses != 0, 7'h7f};
        end
    end

    always @(posedge clk) begin
        pcm_valid <= 0;
        if (!reset_n || !enabled || (wr && addr_reset && io_wdata[0])) begin
            reset_held <= reset_n && enabled;
            response0 <= 0; response1 <= 0; responses <= 0;
            parser <= 0; command <= 0; arg_low <= 0;
            time_constant <= 8'ha6; dac <= 8'h80; speaker <= 0;
            playing <= 0; paused <= 0; silence_mode <= 0;
            request <= 0; remaining <= 0; sample_count <= 0;
            irq <= 0; unsupported <= 0; underrun <= 0; phase <= 0;
        end else if (reset_held) begin
            if (wr && addr_reset && !io_wdata[0]) begin
                reset_held <= 0;
                response0 <= 8'haa; responses <= 1;
            end
        end else begin
            if (us_tick) phase <= phase + 32'd1000000 - CLOCK_HZ;
            else phase <= phase + 32'd1000000;

            if (rd && addr_stat) irq <= 0;
            if (rd && addr_data && responses != 0) begin
                response0 <= response1; responses <= responses - 1'b1;
            end

            // Fixed sample deadlines. A late DMA holds the last DAC sample;
            // no extra byte is requested until the pending one is accepted.
            if (playing && !paused && !control_pause && !start_block && us_tick) begin
                if (sample_count > 1) sample_count <= sample_count - 1'b1;
                else begin
                    sample_count <= period_us;
                    if (silence_mode) begin
                        dac <= 8'h80; pcm_valid <= 1;
                        remaining <= remaining - 1'b1;
                        if (remaining == 1) begin playing <= 0; irq <= 1; end
                    end else if (!request || dma_accept) request <= 1;
                    else underrun <= 1;
                end
            end
            if (dma_accept) begin
                dac <= dma_data; pcm_valid <= 1;
                // Preserve a new deadline coincident with this acceptance.
                request <= us_tick && sample_count == 1;
                remaining <= remaining - 1'b1;
                if (remaining == 1) begin
                    playing <= 0; request <= 0; irq <= 1;
                end
            end

            if (cmd_write) begin
                case (parser)
                    1: begin
                        parser <= 0;
                        case (command)
                            8'h10: begin dac <= io_wdata; pcm_valid <= 1; end
                            8'h40: time_constant <= io_wdata;
                            8'he0: begin response0 <= ~io_wdata; responses <= 1; end
                            default: begin arg_low <= io_wdata; parser <= 2; end
                        endcase
                    end
                    2: begin
                        parser <= 0;
                        remaining <= {1'b0,io_wdata,arg_low} + 17'd1;
                        sample_count <= period_us;
                        playing <= 1; paused <= 0; request <= 0;
                        silence_mode <= command == 8'h80;
                    end
                    default: begin
                        command <= io_wdata;
                        case (io_wdata)
                            8'h10,8'h14,8'h40,8'h80,8'he0: parser <= 1;
                            8'he1: begin
                                response0 <= 8'd1; response1 <= 8'd5; responses <= 2;
                            end
                            8'hd0: paused <= 1;
                            8'hd4: paused <= 0;
                            // DSP 1.xx pauses DMA on either speaker command.
                            8'hd1: begin speaker <= 1; paused <= 1; end
                            8'hd3: begin speaker <= 0; paused <= 1; end
                            default: unsupported <= 1;
                        endcase
                    end
                endcase
            end
        end
    end
endmodule
