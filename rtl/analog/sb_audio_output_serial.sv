// SPDX-License-Identifier: GPL-3.0-or-later
// Shared C42/R4/C36, loaded 10k pot and C1/30k input, before rate reduction.
// Two serial MACs instead of four parallel MACs. No precision change.
// Three Q36/40-bit capacitor states per channel, Q36 coefficients; no power amp.
// Input Q28 at consecutive 1.536 MHz timestamps, linear between endpoints.
module sb_audio_output_serial #(parameter integer CLOCK_HZ=50000000)(
    input wire clk,reset_n,enabled,sample_enable,input wire [31 : 0] source_tag,
    input wire signed [31 : 0] source_left,source_right,input wire [1 : 0] volume_setting,
    output wire ready,output reg valid,overrun,clipped,output reg [31 : 0] frame_tag,
    output reg signed [31 : 0] left,right
);
    `include "sb_audio_output_coeffs.svh"
    reg busy,long_period,job_clipped;reg [31 : 0] phase,held_tag,expected_tag;reg [1 : 0] setting,row;reg [2:0] column;
    reg signed [39 : 0] state_l[0 : 2],state_r[0 : 2],next_l[0 : 3],next_r[0 : 3],previous_l,previous_r,old_l,old_r,held_l,held_r;
    reg complete,pending;
    reg signed [31:0] pending_left,pending_right;
    reg [31:0] pending_tag;
    reg [1:0] pending_volume;
    wire can_start=!busy || complete;
    wire accepted=sample_enable && ready;
    wire start=can_start && (pending || accepted);
    wire signed [31:0] input_left=pending?pending_left:source_left,input_right=pending?pending_right:source_right;
    wire [31:0] input_tag=pending?pending_tag:source_tag;
    wire [1:0] input_volume=pending?pending_volume:volume_setting;
    assign ready=reset_n && enabled && (!pending || can_start);
    wire [2:0] col0=column;
    // Keep every data dependency explicit in continuous assignments. A helper
    // function reading globals can leave stale operands in event-driven tools.
    wire signed [39:0] operand_l0=col0<3 ? state_l[col0] : col0==3 ? old_l : col0==4 ? held_l : 40'sd0;
    wire signed [39:0] operand_r0=col0<3 ? state_r[col0] : col0==3 ? old_r : col0==4 ? held_r : 40'sd0;
    wire signed [39:0] coeff0=coefficient(setting,long_period,row,col0);
    wire mac_valid,mac_valid_r,mac_overflow,mac_overflow_r;
    wire [1:0] mac_row,mac_row_r;
    wire signed [39:0] mac_left,mac_right;
    wire issue=busy && column<5;
    sb_audio_mac_pipeline #(.WIDTH(40),.FRACTION(36),.ACC_BITS(84)) matrix_l(
        .clk(clk),.reset_n(reset_n),.enabled(enabled),.issue(issue),.first(column==0),.last(column==4),
        .tag(row),.operand(operand_l0),.coefficient(coeff0),.valid(mac_valid),.overflow(mac_overflow),.result_tag(mac_row),.result(mac_left));
    sb_audio_mac_pipeline #(.WIDTH(40),.FRACTION(36),.ACC_BITS(84)) matrix_r(
        .clk(clk),.reset_n(reset_n),.enabled(enabled),.issue(issue),.first(column==0),.last(column==4),
        .tag(row),.operand(operand_r0),.coefficient(coeff0),.valid(mac_valid_r),.overflow(mac_overflow_r),.result_tag(mac_row_r),.result(mac_right));
    function automatic signed [31 : 0] to_q28(input signed [39 : 0] v);
        reg signed [40 : 0] q;begin
            q=v>=0 ? ({v[39],v}+41'sd128)>>>8 : -(((-$signed({v[39],v}))+41'sd128)>>>8);
            return q>41'sd2147483647 ? 32'sh7fffffff : q< -41'sd2147483648 ? 32'sh80000000 : q[31 : 0];
        end
    endfunction
    always @(posedge clk)begin
        valid<=0;
        if(!reset_n || !enabled)begin
            busy<=0;long_period<=0;job_clipped<=0;phase<=0;held_tag<=0;expected_tag<=0;setting<=0;row<=0;column<=0;
            previous_l<=0;previous_r<=0;old_l<=0;old_r<=0;held_l<=0;held_r<=0;complete<=0;pending<=0;pending_left<=0;pending_right<=0;pending_tag<=0;pending_volume<=0;
            valid<=0;overrun<=0;clipped<=0;frame_tag<=0;left<=0;right<=0;
            for(integer i=0;i<3;i++)begin state_l[i]<=0;state_r[i]<=0;end
            for(integer i=0;i<4;i++)begin next_l[i]<=0;next_r[i]<=0;end
        end else begin
            if(mac_valid)begin
                next_l[mac_row]<=mac_left;next_r[mac_row]<=mac_right;
                job_clipped<=job_clipped || mac_overflow || mac_overflow_r;
                if(mac_row==3)complete<=1;
            end
            if(sample_enable && (!ready || source_tag!=expected_tag))overrun<=1;
            if(accepted)expected_tag<=expected_tag+1'b1;
            if(accepted && (!can_start || pending))begin
                pending<=1;pending_left<=source_left;pending_right<=source_right;
                pending_tag<=source_tag;pending_volume<=volume_setting;
            end else if(can_start && pending)pending<=0;
            if(busy && complete)begin
                for(integer i=0;i<3;i++)begin state_l[i]<=next_l[i];state_r[i]<=next_r[i];end
                left<=to_q28(next_l[3]);right<=to_q28(next_r[3]);frame_tag<=held_tag;valid<=1;busy<=0;
                clipped<=job_clipped || next_l[3]>40'sd549755813759 || next_r[3]>40'sd549755813759;
            end
            if(start)begin
                held_l<={input_left,8'd0};held_r<={input_right,8'd0};old_l<=previous_l;old_r<=previous_r;
                previous_l<={input_left,8'd0};previous_r<={input_right,8'd0};setting<=input_volume;held_tag<=input_tag;
                // Duration of the represented interval, independent of processing delay.
                long_period<=phase<CLOCK_HZ%1536000;
                phase<=phase>=CLOCK_HZ%1536000 ? phase-CLOCK_HZ%1536000 : phase+1536000-CLOCK_HZ%1536000;
                busy<=1;row<=0;column<=0;complete<=0;job_clipped<=0;
            end else if(busy && !complete)begin
                if(column==4)begin
                    if(row==3)column<=5;else begin row<=row+1'b1;column<=0;end
                end else if(column<5)column<=column+1'b1;
            end
        end
    end
endmodule
