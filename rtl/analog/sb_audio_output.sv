// SPDX-License-Identifier: GPL-3.0-or-later
// Shared C42/R4/C36, loaded 10k pot and C1/30k input, before rate reduction.
// Three Q36/40-bit capacitor states per channel, Q36 coefficients; no power amp.
// Input Q28 at consecutive 1.536 MHz timestamps, linear between endpoints.
module sb_audio_output #(parameter integer CLOCK_HZ=50000000)(
    input wire clk,reset_n,enabled,sample_enable,input wire [31 : 0] source_tag,
    input wire signed [31 : 0] source_left,source_right,input wire [1 : 0] volume_setting,
    output wire ready,output reg valid,overrun,clipped,output reg [31 : 0] frame_tag,
    output reg signed [31 : 0] left,right
);
    `include "sb_audio_output_coeffs.svh"
    reg busy,long_period,job_clipped;reg [31 : 0] phase,held_tag,expected_tag;reg [1 : 0] setting,row,part;
    reg signed [39 : 0] state_l[0 : 2],state_r[0 : 2],next_l[0 : 3],next_r[0 : 3],previous_l,previous_r,old_l,old_r,held_l,held_r;
    reg signed [83 : 0] accumulator_l,accumulator_r;
    assign ready=reset_n && enabled && !busy;
    wire [2 : 0] col0={part,1'b0},col1={part,1'b0}+3'd1;
    // Keep every data dependency explicit in continuous assignments. A helper
    // function reading globals can leave stale operands in event-driven tools.
    wire signed [39:0] operand_l0=col0<3 ? state_l[col0] : col0==3 ? old_l : col0==4 ? held_l : 40'sd0;
    wire signed [39:0] operand_l1=col1<3 ? state_l[col1] : col1==3 ? old_l : col1==4 ? held_l : 40'sd0;
    wire signed [39:0] operand_r0=col0<3 ? state_r[col0] : col0==3 ? old_r : col0==4 ? held_r : 40'sd0;
    wire signed [39:0] operand_r1=col1<3 ? state_r[col1] : col1==3 ? old_r : col1==4 ? held_r : 40'sd0;
    wire signed [39 : 0] coeff0=coefficient(setting,long_period,row,col0),coeff1=coefficient(setting,long_period,row,col1);
    wire signed [79 : 0] product_l0=operand_l0*coeff0,product_l1=operand_l1*coeff1;
    wire signed [79 : 0] product_r0=operand_r0*coeff0,product_r1=operand_r1*coeff1;
    wire signed [83 : 0] total_l=accumulator_l+{{4{product_l0[79]}},product_l0}+{{4{product_l1[79]}},product_l1};
    wire signed [83 : 0] total_r=accumulator_r+{{4{product_r0[79]}},product_r0}+{{4{product_r1[79]}},product_r1};
    function automatic signed [83 : 0] rounding(input signed [83 : 0] v);
        return v>=0 ? (v+84'sd34359738368)>>>36 : -(((-v)+84'sd34359738368)>>>36);
    endfunction
    function automatic signed [39 : 0] limit(input signed [83 : 0] v);
        return v>84'sd549755813887 ? 40'sh7fffffffff : v< -84'sd549755813888 ? 40'sh8000000000 : v[39 : 0];
    endfunction
    function automatic signed [31 : 0] to_q28(input signed [39 : 0] v);
        reg signed [40 : 0] q;begin
            q=v>=0 ? ({v[39],v}+41'sd128)>>>8 : -(((-$signed({v[39],v}))+41'sd128)>>>8);
            return q>41'sd2147483647 ? 32'sh7fffffff : q< -41'sd2147483648 ? 32'sh80000000 : q[31 : 0];
        end
    endfunction
    wire signed [83 : 0] rounded_l=rounding(total_l),rounded_r=rounding(total_r);
    wire overflow=rounded_l>84'sd549755813887 || rounded_l< -84'sd549755813888 || rounded_r>84'sd549755813887 || rounded_r< -84'sd549755813888;
    always @(posedge clk)begin
        valid<=0;
        if(!reset_n || !enabled)begin
            busy<=0;long_period<=0;job_clipped<=0;phase<=0;held_tag<=0;expected_tag<=0;setting<=0;row<=0;part<=0;
            previous_l<=0;previous_r<=0;old_l<=0;old_r<=0;held_l<=0;held_r<=0;accumulator_l<=0;accumulator_r<=0;
            valid<=0;overrun<=0;clipped<=0;frame_tag<=0;left<=0;right<=0;
            for(integer i=0;i<3;i++)begin state_l[i]<=0;state_r[i]<=0;end
            for(integer i=0;i<4;i++)begin next_l[i]<=0;next_r[i]<=0;end
        end else begin
            if(sample_enable && (!ready || source_tag!=expected_tag))overrun<=1;
            if(sample_enable && ready)begin
                expected_tag<=expected_tag+1'b1;held_l<={source_left,8'd0};held_r<={source_right,8'd0};old_l<=previous_l;old_r<=previous_r;
                previous_l<={source_left,8'd0};previous_r<={source_right,8'd0};setting<=volume_setting;held_tag<=source_tag;
                // Duration of the represented interval, independent of processing delay.
                long_period<=phase<CLOCK_HZ%1536000;
                phase<=phase>=CLOCK_HZ%1536000 ? phase-CLOCK_HZ%1536000 : phase+1536000-CLOCK_HZ%1536000;
                busy<=1;row<=0;part<=0;accumulator_l<=0;accumulator_r<=0;job_clipped<=0;
            end else if(busy)begin
                if(row==3 && part==3)begin
                    for(integer i=0;i<3;i++)begin state_l[i]<=next_l[i];state_r[i]<=next_r[i];end
                    left<=to_q28(next_l[3]);right<=to_q28(next_r[3]);frame_tag<=held_tag;valid<=1;busy<=0;
                    clipped<=job_clipped || next_l[3]>40'sd549755813759 || next_r[3]>40'sd549755813759;
                end else if(part==2)begin
                    next_l[row]<=limit(rounded_l);next_r[row]<=limit(rounded_r);accumulator_l<=0;accumulator_r<=0;
                    job_clipped<=job_clipped || overflow;
                    if(row==3)part<=3;else begin row<=row+1'b1;part<=0;end
                end else begin accumulator_l<=total_l;accumulator_r<=total_r;part<=part+1'b1;end
            end
        end
    end
endmodule
