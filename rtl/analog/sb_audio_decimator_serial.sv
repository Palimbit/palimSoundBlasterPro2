// SPDX-License-Identifier: GPL-3.0-or-later
// Same Q28/Q30 FIR as sb_audio_decimator, one MAC shared by both channels.
// Stereo memories retain the original synchronous, collision-free schedule.
module sb_audio_decimator_serial #(parameter integer DECIMATION=4)(
    input wire clk,reset_n,enabled,sample_enable,
    input wire signed [31:0] left_volts,right_volts,
    output wire ready,output reg valid,overrun,clip_left,clip_right,
    output wire clipped,output reg signed [31:0] left,right
);
    initial if(DECIMATION!=2 && DECIMATION!=4 && DECIMATION!=8)$error("supported ratios 2/4/8");
    localparam integer TAPS=48*DECIMATION+1;
    localparam integer ADDRESS_BITS=$clog2(TAPS+DECIMATION),DEPTH=1<<ADDRESS_BITS;
    `include "sb_audio_decimator_coeffs.svh"
    (* ramstyle = "no_rw_check" *) reg signed [31:0] history_left[0:DEPTH-1],history_right[0:DEPTH-1];
    reg signed [31:0] read_left,read_right;
    reg [ADDRESS_BITS-1:0] write_pointer,job_base;
    reg [$clog2(DECIMATION)-1:0] phase;
    reg [8:0] valid_count,job_count;
    reg [9:0] issue_index;
    reg busy,pipe_valid,pipe_last,pipe_use,pipe_right;
    reg signed [31:0] pipe_coefficient;
    reg product_valid,product_last,product_right;
    reg signed [63:0] product;
    reg finish_pending,finish_right;
    reg signed [71:0] finish_value;
    reg signed [71:0] accumulator_left,accumulator_right;
    assign ready=reset_n && enabled && (!busy || phase!=DECIMATION-1);
    assign clipped=clip_left || clip_right;
    wire accepted=sample_enable && ready;
    wire request=reset_n && enabled && busy && issue_index<2*TAPS;
    wire [8:0] tap_index=issue_index[9:1];
    wire [ADDRESS_BITS-1:0] read_address=job_base-ADDRESS_BITS'(tap_index);
    always @(posedge clk)begin
        if(accepted)begin history_left[write_pointer]<=left_volts;history_right[write_pointer]<=right_volts;end
        if(request && !issue_index[0])begin read_left<=history_left[read_address];read_right<=history_right[read_address];end
    end
    wire signed [31:0] operand=pipe_use?(pipe_right?read_right:read_left):32'sd0;
    wire signed [71:0] total=(product_right?accumulator_right:accumulator_left)+{{8{product[63]}},product};
    function automatic [32:0] finish(input signed [71:0] value);
        reg signed [71:0] rounded;
        begin
            rounded=$signed(value+72'sd536870912-72'(value<0))>>>30;
            if(rounded>72'sd2147483647)finish={1'b1,32'h7fffffff};
            else if(rounded< -72'sd2147483648)finish={1'b1,32'h80000000};
            else finish={1'b0,rounded[31:0]};
        end
    endfunction
    always @(posedge clk)begin
        valid<=0;
        if(!reset_n || !enabled)begin
            write_pointer<=0;job_base<=0;phase<=0;valid_count<=0;job_count<=0;issue_index<=0;
            busy<=0;pipe_valid<=0;pipe_last<=0;pipe_use<=0;pipe_right<=0;pipe_coefficient<=0;
            product_valid<=0;product_last<=0;product_right<=0;product<=0;finish_pending<=0;finish_right<=0;finish_value<=0;
            accumulator_left<=0;accumulator_right<=0;left<=0;right<=0;overrun<=0;clip_left<=0;clip_right<=0;
        end else begin
            pipe_valid<=request;product_valid<=pipe_valid;finish_pending<=product_valid && product_last;
            if(pipe_valid)begin
                product<=operand*pipe_coefficient;product_last<=pipe_last;product_right<=pipe_right;
            end
            if(finish_pending)begin
                if(finish_right)begin {clip_right,right}<=finish(finish_value);valid<=1;busy<=0;end
                else {clip_left,left}<=finish(finish_value);
            end
            if(sample_enable && !ready)overrun<=1;
            if(request)begin
                issue_index<=issue_index+1'b1;pipe_last<=tap_index==TAPS-1;
                pipe_right<=issue_index[0];pipe_use<=tap_index<job_count;
                pipe_coefficient<=coefficient(tap_index);
            end
            if(accepted)begin
                write_pointer<=write_pointer+1'b1;
                if(valid_count<TAPS)valid_count<=valid_count+1'b1;
                if(phase==DECIMATION-1)begin
                    phase<=0;job_base<=write_pointer;job_count<=valid_count<TAPS?valid_count+9'd1:9'(TAPS);
                    busy<=1;issue_index<=0;pipe_valid<=0;accumulator_left<=0;accumulator_right<=0;
                end else phase<=phase+1'b1;
            end
            if(product_valid)begin
                if(product_last)begin finish_value<=total;finish_right<=product_right;end
                else if(product_right)accumulator_right<=total;
                else accumulator_left<=total;
            end
        end
    end
endmodule
