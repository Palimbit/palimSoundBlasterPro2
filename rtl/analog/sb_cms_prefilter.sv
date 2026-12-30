// SPDX-License-Identifier: GPL-3.0-or-later
// Isolated CMS branch contribution: fast-grid RC response, then rate reduction.
// Inputs are equivalent Q28 injected-current volts, not raw CMS PCM.
// Output already includes the CMS mix pole/gain: do not filter it again in U11.
module sb_cms_prefilter #(parameter integer CLOCK_HZ=50000000,OUTPUT_HZ=384000)(
    input wire clk,reset_n,enabled,
    input wire signed [31:0] source_left,source_right,
    output reg signed [31:0] left,right,
    output reg valid,overrun,clipped
);
    localparam integer FAST_HZ=1536000,RATIO=FAST_HZ/OUTPUT_HZ;
    initial begin
        if(CLOCK_HZ!=50000000 && CLOCK_HZ!=28125000)$error("supported system clock");
        if(OUTPUT_HZ!=192000 && OUTPUT_HZ!=384000)$error("supported output grid");
    end
    wire signed [31:0] fast_left,fast_right;wire fast_valid;wire [15:0] fast_cycles;
    sb_audio_fast_aperture #(.CLOCK_HZ(CLOCK_HZ),.OUTPUT_HZ(FAST_HZ)) aperture(
        .clk(clk),.reset_n(reset_n),.enabled(enabled),.source_left(source_left),.source_right(source_right),
        .left(fast_left),.right(fast_right),.valid(fast_valid),.window_cycles(fast_cycles));
    `include "sb_cms_prefilter_coeffs.svh"
    reg signed [31:0] state_l[0:2],state_r[0:2],next_l[0:2],next_r[0:2],held_l,held_r;
    reg busy,long_period,publish,job_clipped,group_clipped;
    reg [3:0] slot;reg [1:0] row;reg [$clog2(RATIO)-1:0] phase;
    reg signed [67:0] accumulator_l,accumulator_r;
    wire [1:0] selected=source_index(slot);
    wire signed [31:0] operand_l=selected==3?held_l:state_l[selected];
    wire signed [31:0] operand_r=selected==3?held_r:state_r[selected];
    wire signed [31:0] coeff=coefficient(slot,long_period);
    wire signed [63:0] product_l=operand_l*coeff,product_r=operand_r*coeff;
    wire signed [67:0] total_l=accumulator_l+{{4{product_l[63]}},product_l};
    wire signed [67:0] total_r=accumulator_r+{{4{product_r[63]}},product_r};
    function automatic signed [67:0] rounding(input signed [67:0] value);
        return value>=0?(value+68'sd536870912)>>>30:-(((-value)+68'sd536870912)>>>30);
    endfunction
    function automatic signed [31:0] limit(input signed [67:0] value);
        return value>68'sd2147483647 ? 32'sh7fffffff : value< -68'sd2147483648 ? 32'sh80000000 : value[31:0];
    endfunction
    wire signed [67:0] rounded_l=rounding(total_l),rounded_r=rounding(total_r);
    wire overflow=rounded_l>68'sd2147483647 || rounded_l< -68'sd2147483648 || rounded_r>68'sd2147483647 || rounded_r< -68'sd2147483648;
    always @(posedge clk)begin
        valid<=0;
        if(!reset_n || !enabled)begin
            busy<=0;long_period<=0;publish<=0;job_clipped<=0;group_clipped<=0;slot<=0;row<=0;phase<=0;
            accumulator_l<=0;accumulator_r<=0;held_l<=0;held_r<=0;left<=0;right<=0;overrun<=0;clipped<=0;
            for(integer i=0;i<3;i++)begin state_l[i]<=0;state_r[i]<=0;next_l[i]<=0;next_r[i]<=0;end
        end else begin
            if(fast_valid && busy)overrun<=1;
            if(fast_valid && !busy)begin
                held_l<=fast_left;held_r<=fast_right;long_period<=fast_cycles==CLOCK_HZ/FAST_HZ+1;
                publish<=phase==RATIO-1;phase<=phase==RATIO-1?0:phase+1'b1;
                busy<=1;slot<=0;row<=0;accumulator_l<=0;accumulator_r<=0;job_clipped<=0;
            end else if(busy)begin
                if(slot==10)begin
                    for(integer i=0;i<3;i++)begin state_l[i]<=next_l[i];state_r[i]<=next_r[i];end
                    busy<=0;
                    if(publish)begin
                        left<=next_l[2];right<=next_r[2];valid<=1;clipped<=group_clipped || job_clipped;group_clipped<=0;
                    end else group_clipped<=group_clipped || job_clipped;
                end else begin
                    slot<=slot+1'b1;
                    if(slot==2 || slot==5 || slot==9)begin
                        next_l[row]<=limit(rounded_l);next_r[row]<=limit(rounded_r);row<=row+1'b1;
                        job_clipped<=job_clipped || overflow;accumulator_l<=0;accumulator_r<=0;
                    end else begin accumulator_l<=total_l;accumulator_r<=total_r;end
                end
            end
        end
    end
endmodule
