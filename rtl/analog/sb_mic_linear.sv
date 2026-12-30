// SPDX-License-Identifier: GPL-3.0-or-later
// Isolated ideal linear microphone reference, T2 off. No AGC or op-amp rails.
// Synchronous 1.536 MHz interval means; states start at a precharged DC point.
module sb_mic_linear #(parameter integer CLOCK_HZ=50000000)(
    input wire clk,reset_n,enabled,input wire signed [31:0] source_volts,
    output reg valid,overrun,state_clipped,adc_clipped,
    output reg signed [31:0] microphone_volts,output reg [7:0] adc_sample,output reg [31:0] frame_tag
);
    wire fast_valid;wire signed [31:0] fast_volts;wire [15:0] fast_cycles;
    sb_audio_fast_aperture #(.CLOCK_HZ(CLOCK_HZ)) aperture(.clk(clk),.reset_n(reset_n),.enabled(enabled),.source_left(source_volts),.source_right(32'sd0),
        .left(fast_volts),.right(),.valid(fast_valid),.window_cycles(fast_cycles));
    `include "sb_mic_linear_coeffs.svh"
    localparam signed [39:0] BIAS=40'sd96405021320; // 5*39/139 V, nearest Q36.
    localparam signed [47:0] DAC_STEP=48'sd745654016; // Existing Q28 DAC scale, extended to Q36.
    reg signed [39:0] state[0:4],next_state[0:4],held;
    reg signed [83:0] accumulator;reg busy,long_period,job_clipped;reg [2:0] row;reg [1:0] part;reg [31:0] next_tag;
    wire [2:0] col0={part,1'b0},col1={part,1'b0}+3'd1;
    wire signed [39:0] operand0=col0<5?state[col0]:held,operand1=col1<5?state[col1]:held;
    wire signed [79:0] product0=operand0*coefficient(long_period,row,col0),product1=operand1*coefficient(long_period,row,col1);
    wire signed [83:0] total=accumulator+{{4{product0[79]}},product0}+{{4{product1[79]}},product1};
    wire signed [83:0] rounded=total>=0?(total+84'sd34359738368)>>>36:-(((-total)+84'sd34359738368)>>>36);
    wire overflow=rounded>84'sd549755813887 || rounded< -84'sd549755813888;
    wire signed [39:0] limited=rounded>84'sd549755813887 ? 40'sh7fffffffff : rounded< -84'sd549755813888 ? 40'sh8000000000 : rounded[39:0];
    wire signed [41:0] absolute_volts=$signed({{2{next_state[4][39]}},next_state[4]})+42'(BIAS);
    reg [7:0] quantized,trial;
    always @* begin
        quantized=0;trial=0;
        for(integer bit_no=7;bit_no>=0;bit_no--)begin
            trial=quantized | (8'd1<<bit_no);
            if($signed(absolute_volts)>=$signed({40'd0,trial})*DAC_STEP)quantized=trial;
        end
    end
    wire signed [42:0] q28=absolute_volts>=0?(absolute_volts+43'sd128)>>>8:-(((-absolute_volts)+43'sd128)>>>8);
    always @(posedge clk)begin
        valid<=0;
        if(!reset_n || !enabled)begin
            busy<=0;long_period<=0;job_clipped<=0;accumulator<=0;row<=0;part<=0;held<=0;next_tag<=0;frame_tag<=0;
            overrun<=0;state_clipped<=0;adc_clipped<=0;adc_sample<=129;microphone_volts<=32'((BIAS+40'sd128)>>>8);
            for(integer i=0;i<5;i++)begin state[i]<=0;next_state[i]<=0;end
        end else begin
            if(fast_valid && busy)overrun<=1;
            if(fast_valid && !busy)begin
                held<={fast_volts,8'd0};long_period<=fast_cycles==CLOCK_HZ/1536000+1;busy<=1;row<=0;part<=0;accumulator<=0;job_clipped<=0;
            end else if(busy)begin
                if(part==3)begin
                    for(integer i=0;i<5;i++)state[i]<=next_state[i];
                    microphone_volts<=q28>43'sd2147483647 ? 32'sh7fffffff : q28< -43'sd2147483648 ? 32'sh80000000 : q28[31:0];
                    adc_sample<=quantized;adc_clipped<=absolute_volts<0 || absolute_volts>48'sd255*DAC_STEP;
                    state_clipped<=job_clipped || q28>43'sd2147483647 || q28< -43'sd2147483648;
                    frame_tag<=next_tag;next_tag<=next_tag+1'b1;valid<=1;busy<=0;
                end else if(part==2)begin
                    next_state[row]<=limited;job_clipped<=job_clipped || overflow;accumulator<=0;
                    if(row==4)part<=3;else begin row<=row+1'b1;part<=0;end
                end else begin accumulator<=total;part<=part+1'b1;end
            end
        end
    end
endmodule
