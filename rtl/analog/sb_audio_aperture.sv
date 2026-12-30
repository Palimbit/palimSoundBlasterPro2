// SPDX-License-Identifier: GPL-3.0-or-later
// Clock-resolved boxcar aperture for held source levels, not a DAC model.
// Input on each rising edge describes the interval just ending. Registered
// producers on this same edge naturally take effect in the following interval.
module sb_audio_aperture #(
    parameter integer CLOCK_HZ=50000000, OUTPUT_HZ=192000
)(
    input wire clk,reset_n,enabled,
    input wire signed [31:0] source_left,source_right,
    output reg signed [31:0] left,right,
    output reg valid,
    output reg [15:0] window_cycles
);
    localparam integer MAX_COUNT=(CLOCK_HZ+OUTPUT_HZ-1)/OUTPUT_HZ;
    localparam integer CW=$clog2(MAX_COUNT+1), SW=32+$clog2(MAX_COUNT);
    initial begin
        if(OUTPUT_HZ<=0 || CLOCK_HZ<=OUTPUT_HZ || MAX_COUNT>65535)
            $error("unsupported aperture period");
        if(CLOCK_HZ/OUTPUT_HZ<=SW)
            $error("divider must finish before the next aperture closes");
    end
    reg [31:0] phase;
    wire boundary=phase>=CLOCK_HZ-OUTPUT_HZ;
    reg [CW-1:0] count;
    reg signed [SW-1:0] sum_l,sum_r;
    wire signed [SW-1:0] area_l=sum_l+{{(SW-32){source_left[31]}},source_left};
    wire signed [SW-1:0] area_r=sum_r+{{(SW-32){source_right[31]}},source_right};
    reg busy,negative_l,negative_r;
    reg [$clog2(SW+1)-1:0] remaining;
    reg [CW-1:0] divisor,remainder_l,remainder_r;
    reg [SW-1:0] dividend_l,dividend_r,quotient_l,quotient_r;
    wire [CW:0] shift_l={remainder_l,dividend_l[SW-1]};
    wire [CW:0] shift_r={remainder_r,dividend_r[SW-1]};
    wire ge_l=shift_l>={1'b0,divisor},ge_r=shift_r>={1'b0,divisor};
    wire [CW:0] next_rem_l=ge_l?shift_l-{1'b0,divisor}:shift_l;
    wire [CW:0] next_rem_r=ge_r?shift_r-{1'b0,divisor}:shift_r;
    wire [SW-1:0] next_q_l={quotient_l[SW-2:0],ge_l};
    wire [SW-1:0] next_q_r={quotient_r[SW-2:0],ge_r};
    wire [SW-1:0] rounded_l=next_q_l+((next_rem_l<<1)>={1'b0,divisor});
    wire [SW-1:0] rounded_r=next_q_r+((next_rem_r<<1)>={1'b0,divisor});
    always @(posedge clk)begin
        valid<=0;
        if(!reset_n || !enabled)begin
            phase<=0;count<=0;sum_l<=0;sum_r<=0;left<=0;right<=0;
            busy<=0;remaining<=0;divisor<=0;remainder_l<=0;remainder_r<=0;
            dividend_l<=0;dividend_r<=0;quotient_l<=0;quotient_r<=0;
            negative_l<=0;negative_r<=0;window_cycles<=0;
        end else begin
            if(boundary)begin
                phase<=phase+OUTPUT_HZ-CLOCK_HZ;count<=0;sum_l<=0;sum_r<=0;
                // Both dividers run while the next window accumulates.
                busy<=1;remaining<=SW;divisor<=count+1'b1;
                negative_l<=area_l[SW-1];negative_r<=area_r[SW-1];
                dividend_l<=area_l[SW-1]?-area_l:area_l;
                dividend_r<=area_r[SW-1]?-area_r:area_r;
                quotient_l<=0;quotient_r<=0;remainder_l<=0;remainder_r<=0;
            end else begin
                phase<=phase+OUTPUT_HZ;count<=count+1'b1;sum_l<=area_l;sum_r<=area_r;
            end
            if(busy)begin
                dividend_l<=dividend_l<<1;dividend_r<=dividend_r<<1;
                remainder_l<=next_rem_l[CW-1:0];remainder_r<=next_rem_r[CW-1:0];
                quotient_l<=next_q_l;quotient_r<=next_q_r;remaining<=remaining-1'b1;
                if(remaining==1)begin
                    left<=negative_l?-$signed(rounded_l):$signed(rounded_l);
                    right<=negative_r?-$signed(rounded_r):$signed(rounded_r);
                    window_cycles<=divisor;valid<=1;busy<=0;
                end
            end
        end
    end
endmodule
