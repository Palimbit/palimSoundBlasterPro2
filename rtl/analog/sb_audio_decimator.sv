// SPDX-License-Identifier: GPL-3.0-or-later
// Isolated stereo Q28 antialias FIR + integer decimation (2,4,8).
// One synchronous clock. No native-source rate conversion, CDC or PCM scaling.
module sb_audio_decimator #(parameter integer DECIMATION=4)(
    input wire clk,reset_n,enabled,sample_enable,
    input wire signed [31:0] left_volts,right_volts,
    output wire ready,
    output reg valid,overrun,clip_left,clip_right,
    output wire clipped,
    output reg signed [31:0] left,right
);
    initial if(DECIMATION!=2 && DECIMATION!=4 && DECIMATION!=8)$error("supported integer ratios: 2,4,8");
    localparam integer TAPS=48*DECIMATION+1;
    localparam integer ADDRESS_BITS=$clog2(TAPS+DECIMATION),DEPTH=1<<ADDRESS_BITS;
    `include "sb_audio_decimator_coeffs.svh"
    // No clear/reset on the arrays. The validity count masks unwritten history.
    // No consumed read/write collision is permitted; padding holds the snapshot.
    (* ramstyle = "no_rw_check" *) reg signed [31:0] history_left[0:DEPTH-1];
    (* ramstyle = "no_rw_check" *) reg signed [31:0] history_right[0:DEPTH-1];
    reg signed [31:0] read_left,read_right;
    reg [ADDRESS_BITS-1:0] write_pointer,job_base;
    reg [$clog2(DECIMATION)-1:0] phase;
    reg [8:0] valid_count,job_count,issue_index;
    reg busy,pipe_valid,pipe_last,pipe_use;
    reg signed [31:0] pipe_coefficient;
    reg signed [71:0] accumulator_left,accumulator_right;
    assign ready=reset_n && enabled && (!busy || phase!=DECIMATION-1);
    assign clipped=clip_left || clip_right;
    wire accepted=sample_enable && ready;
    wire request=reset_n && enabled && busy && issue_index<TAPS;
    wire [ADDRESS_BITS-1:0] read_address=job_base-ADDRESS_BITS'(issue_index);
    wire use_history=issue_index<job_count;
    always @(posedge clk)begin
        if(accepted)begin history_left[write_pointer]<=left_volts;history_right[write_pointer]<=right_volts;end
        if(request)begin read_left<=history_left[read_address];read_right<=history_right[read_address];end
    end
    wire signed [31:0] operand_left=pipe_use?read_left:32'sd0;
    wire signed [31:0] operand_right=pipe_use?read_right:32'sd0;
    wire signed [63:0] product_left=operand_left*pipe_coefficient,product_right=operand_right*pipe_coefficient;
    wire signed [71:0] total_left=accumulator_left+{{8{product_left[63]}},product_left};
    wire signed [71:0] total_right=accumulator_right+{{8{product_right[63]}},product_right};
    function automatic [32:0] finish(input signed [71:0] total);
        reg signed [71:0] rounded;
        begin
            rounded=total>=0?(total+72'sd536870912)>>>30:-(((-total)+72'sd536870912)>>>30);
            if(rounded>72'sd2147483647)finish={1'b1,32'h7fffffff};
            else if(rounded< -72'sd2147483648)finish={1'b1,32'h80000000};
            else finish={1'b0,rounded[31:0]};
        end
    endfunction
    always @(posedge clk)begin
        valid<=0;
        if(!reset_n || !enabled)begin
            write_pointer<=0;job_base<=0;phase<=0;valid_count<=0;job_count<=0;issue_index<=0;
            busy<=0;pipe_valid<=0;pipe_last<=0;pipe_use<=0;pipe_coefficient<=0;
            accumulator_left<=0;accumulator_right<=0;left<=0;right<=0;overrun<=0;clip_left<=0;clip_right<=0;
        end else begin
            pipe_valid<=request;
            if(sample_enable && !ready)overrun<=1;
            if(request)begin
                issue_index<=issue_index+9'd1;pipe_last<=issue_index==TAPS-1;
                pipe_use<=use_history;pipe_coefficient<=coefficient(issue_index);
            end
            if(accepted)begin
                write_pointer<=write_pointer+1'b1;
                if(valid_count<TAPS)valid_count<=valid_count+9'd1;
                if(phase==DECIMATION-1)begin
                    phase<=0;job_base<=write_pointer;job_count<=valid_count<TAPS?valid_count+9'd1:9'(TAPS);
                    busy<=1;issue_index<=0;pipe_valid<=0;accumulator_left<=0;accumulator_right<=0;
                end else phase<=phase+1'b1;
            end
            if(pipe_valid)begin
                if(pipe_last)begin
                    {clip_left,left}<=finish(total_left);{clip_right,right}<=finish(total_right);valid<=1;busy<=0;
                end else begin accumulator_left<=total_left;accumulator_right<=total_right;end
            end
        end
    end
endmodule
