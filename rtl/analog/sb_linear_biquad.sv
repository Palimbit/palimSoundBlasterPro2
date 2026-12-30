// SPDX-License-Identifier: GPL-3.0-or-later
// Signed Q20 volts, coefficients Q28; round nearest, ties away from zero.
// One synchronous clock, accepted sample at each asserted sample_enable.
module sb_linear_biquad #(
    parameter integer B0=268435456,B1=0,B2=0,A1=0,A2=0
)(
    input wire clk,reset_n,enabled,sample_enable,
    input wire signed [23:0] sample,
    output reg signed [23:0] result,
    output reg valid,clipped
);
    reg signed [23:0] x1,x2,y1,y2;
    wire signed [55:0] p0=sample*$signed(B0),p1=x1*$signed(B1),p2=x2*$signed(B2);
    wire signed [55:0] p3=y1*$signed(A1),p4=y2*$signed(A2);
    wire signed [63:0] sum={{8{p0[55]}},p0}+{{8{p1[55]}},p1}+{{8{p2[55]}},p2}
        -{{8{p3[55]}},p3}-{{8{p4[55]}},p4};
    wire signed [63:0] rounded=sum>=0 ? (sum+64'sd134217728)>>>28 : -(((-sum)+64'sd134217728)>>>28);
    wire overflow=rounded>64'sd8388607 || rounded< -64'sd8388608;
    wire signed [23:0] next_value=rounded>64'sd8388607 ? 24'sh7fffff :
        rounded< -64'sd8388608 ? 24'sh800000 : rounded[23:0];
    always @(posedge clk)begin
        valid<=0;
        if(!reset_n || !enabled)begin
            x1<=0;x2<=0;y1<=0;y2<=0;result<=0;clipped<=0;
        end else if(sample_enable)begin
            x2<=x1;x1<=sample;y2<=y1;y1<=next_value;
            result<=next_value;clipped<=overflow;valid<=1;
        end
    end
endmodule
