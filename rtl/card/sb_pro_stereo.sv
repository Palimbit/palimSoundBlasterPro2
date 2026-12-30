// SPDX-License-Identifier: GPL-3.0-or-later
// Sound Blaster Pro stereo switch for digitized sound: one DAC byte stream,
// routed alternately to two held channels while the mixer's stereo bit is set.
// Behavioural: nothing public shows what clocks the real switch or when it
// restarts. See docs/pro2/stereo-switch.md.
//
//  - The switch advances on each per-sample DMA request pulse of the DSP.
//  - It restarts when the PC writes the mixer output control or resets the
//    mixer, and on a machine reset. Creative's stereo procedure writes the
//    output control (output filter off) after the silent byte and before the
//    stream; with this restart the stream's first byte goes left.
//  - first_left=1: the first byte after a restart goes left (Creative). 0
//    sends it right.
//  - In mono both channels follow the DAC byte.
module sb_pro_stereo #(parameter integer CLOCK_HZ=50000000)(
    input wire clk,reset_n,
    input wire stereo,              // mixer register 0Eh bit 1
    input wire restart,             // mixer reset or output control written
    input wire first_left,          // 1: first byte after a restart goes left (Creative)
    input wire [7:0] dac_raw,       // DSP port 1
    input wire sample_request,      // DSP per-sample DMA request (T1)
    input wire byte_taken,          // DSP took a byte from the PC or the DMA
    output wire [7:0] left,right,
    output reg right_selected       // channel the current byte belongs to
);
    // The DSP writes the DAC one instruction after it takes the byte. Sample
    // the port a fixed time later, so a byte equal to the previous one (which
    // causes no change on the port) still reaches its channel.
    localparam integer SETTLE=CLOCK_HZ/250000;     // 4 us
    localparam integer SW=$clog2(SETTLE+1);
    reg [SW-1:0] settle;
    reg request_old;
    reg [7:0] hold_left,hold_right,dac_old;
    reg started;                    // a request has been seen since the restart
    wire take=settle==1 || dac_raw!=dac_old;
    assign left=stereo?hold_left:dac_raw;
    assign right=stereo?hold_right:dac_raw;
    always @(posedge clk)begin
        request_old<=sample_request;dac_old<=dac_raw;
        if(settle!=0)settle<=settle-1'b1;
        if(byte_taken)settle<=SW'(SETTLE);
        if(!reset_n)begin
            right_selected<=0;started<=0;settle<=0;request_old<=1;
            hold_left<=8'h80;hold_right<=8'h80;dac_old<=8'h80;
        end else if(restart || !stereo)begin
            // Mono keeps both holds on the DAC so that entering stereo starts
            // from the current level, and keeps the switch at its start.
            started<=0;right_selected<=!first_left;
            hold_left<=dac_raw;hold_right<=dac_raw;
        end else begin
            if(!request_old && sample_request)begin
                // The first request after a restart selects the first channel;
                // every later one moves to the other.
                started<=1;
                if(started)right_selected<=!right_selected;
            end
            if(take)begin
                if(right_selected)hold_right<=dac_raw;else hold_left<=dac_raw;
            end
        end
    end
endmodule
