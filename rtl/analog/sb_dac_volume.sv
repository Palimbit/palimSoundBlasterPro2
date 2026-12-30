// SPDX-License-Identifier: GPL-3.0-or-later
// Optional isolated ideal DAC, loaded pot and incremental TEA input model.
// Six Q28 capacitor states; Q30 transitions; one shared 32x32 multiplier.
// volume_setting selects lower/total resistance = {0,1/4,1/2,1}, NOT knob angle.
// 10k pot nominal assumption, 30k typical input, 10uF C1; no power amplifier.
module sb_dac_volume #(parameter integer SAMPLE_HZ=192000)(
    input wire clk,reset_n,enabled,sample_enable,mute,
    input wire [7:0] dac_code,
    input wire [1:0] volume_setting,
    output wire ready,
    output reg valid,overrun,clipped,
    output wire signed [31:0] filtered_volts,mixed_volts,coupled_volts,cap_c51,cap_c42,cap_c1,
    output reg signed [31:0] input_volts
);
    initial if(SAMPLE_HZ!=192000 && SAMPLE_HZ!=384000)$error("supported sample rates: 192000 or 384000");
    `include "sb_dac_volume_coeffs.svh"
    reg signed [31:0] state[0:5],next_state[0:6],dac_volts;
    reg busy,held_mute;
    reg [1:0] held_volume;
    reg [5:0] slot;
    reg [2:0] row,column;
    reg signed [67:0] accumulator;
    assign ready=!busy && reset_n && enabled;
    assign filtered_volts=state[1];assign mixed_volts=state[2];assign coupled_volts=state[4];
    assign cap_c51=state[0];assign cap_c42=state[3];assign cap_c1=state[5];
    wire signed [31:0] operand=column==6?dac_volts:state[column];
    wire signed [63:0] product=operand*coefficient(held_mute,held_volume,slot);
    wire signed [67:0] total=accumulator+{{4{product[63]}},product};
    wire signed [67:0] rounded=total>=0 ? (total+68'sd536870912)>>>30 : -(((-total)+68'sd536870912)>>>30);
    wire overflow=rounded>68'sd2147483647 || rounded< -68'sd2147483648;
    wire signed [31:0] limited=rounded>68'sd2147483647 ? 32'sh7fffffff :
        rounded< -68'sd2147483648 ? 32'sh80000000 : rounded[31:0];
    wire [39:0] scaled={32'd0,dac_code}*40'd2912711;
    always @(posedge clk)begin
        valid<=0;
        if(!reset_n || !enabled)begin
            busy<=0;held_mute<=0;held_volume<=0;slot<=0;row<=0;column<=0;dac_volts<=0;input_volts<=0;accumulator<=0;
            overrun<=0;clipped<=0;
            for(integer i=0;i<6;i++)state[i]<=0;
            for(integer i=0;i<7;i++)next_state[i]<=0;
        end else begin
            if(sample_enable && busy)overrun<=1;
            if(sample_enable && !busy)begin
                dac_volts<=$signed(scaled[31:0]);held_mute<=mute;held_volume<=volume_setting;
                busy<=1;slot<=0;row<=0;column<=0;accumulator<=0;clipped<=0;
            end else if(busy)begin
                if(slot==49)begin
                    for(integer i=0;i<6;i++)state[i]<=next_state[i];
                    input_volts<=next_state[6];busy<=0;valid<=1;
                end else begin
                    slot<=slot+1;
                    if(column==6)begin
                        next_state[row]<=limited;clipped<=clipped || overflow;
                        row<=row+1;column<=0;accumulator<=0;
                    end else begin column<=column+1;accumulator<=total;end
                end
            end
        end
    end
endmodule
