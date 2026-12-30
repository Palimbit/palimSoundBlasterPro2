// SPDX-License-Identifier: GPL-3.0-or-later
// Isolated ideal U11 equivalent, including shared OPL load and CMS RC networks.
// Inputs are incremental Q28 volts, NOT raw 16-bit PCM from the synthesizers.
// CMS equivalent volts = 1500 ohms * summed injected current; sinking is negative.
// Existing detailed DSP path must feed filtered_volts, never its mixed output.
module sb_mixer_equiv #(parameter integer SAMPLE_HZ=192000)(
    input wire clk,reset_n,enabled,sample_enable,
    input wire signed [31:0] dsp_volts,opl_volts,cms_left_equiv_volts,cms_right_equiv_volts,
    output wire ready,
    output reg valid,overrun,clipped,
    output wire signed [31:0] left_volts,right_volts
);
    initial if(SAMPLE_HZ!=192000 && SAMPLE_HZ!=384000)$error("supported sample rates: 192000 or 384000");
    `include "sb_mixer_equiv_coeffs.svh"
    reg signed [31:0] state[0:6],next_state[0:6],held[0:3];
    reg busy;
    reg [4:0] slot;
    reg [2:0] row;
    reg signed [67:0] accumulator;
    assign ready=!busy && reset_n && enabled;
    assign left_volts=state[5];assign right_volts=state[6];
    wire [3:0] selected=source_index(slot);
    wire signed [31:0] operand=selected<7?state[selected]:held[selected-7];
    wire signed [63:0] product=operand*coefficient(slot);
    wire signed [67:0] total=accumulator+{{4{product[63]}},product};
    wire signed [67:0] rounded=total>=0 ? (total+68'sd536870912)>>>30 : -(((-total)+68'sd536870912)>>>30);
    wire overflow=rounded>68'sd2147483647 || rounded< -68'sd2147483648;
    wire signed [31:0] limited=rounded>68'sd2147483647 ? 32'sh7fffffff :
        rounded< -68'sd2147483648 ? 32'sh80000000 : rounded[31:0];
    wire row_end=slot==1 || slot==4 || slot==7 || slot==10 || slot==13 || slot==20 || slot==27;
    always @(posedge clk)begin
        valid<=0;
        if(!reset_n || !enabled)begin
            busy<=0;slot<=0;row<=0;accumulator<=0;overrun<=0;clipped<=0;
            for(integer i=0;i<7;i++)begin state[i]<=0;next_state[i]<=0;end
            for(integer i=0;i<4;i++)held[i]<=0;
        end else begin
            if(sample_enable && busy)overrun<=1;
            if(sample_enable && !busy)begin
                held[0]<=dsp_volts;held[1]<=opl_volts;held[2]<=cms_left_equiv_volts;held[3]<=cms_right_equiv_volts;
                busy<=1;slot<=0;row<=0;accumulator<=0;clipped<=0;
            end else if(busy)begin
                if(slot==28)begin
                    for(integer i=0;i<7;i++)state[i]<=next_state[i];
                    busy<=0;valid<=1;
                end else begin
                    slot<=slot+5'd1;
                    if(row_end)begin
                        next_state[row]<=limited;clipped<=clipped || overflow;
                        row<=row+3'd1;accumulator<=0;
                    end else accumulator<=total;
                end
            end
        end
    end
endmodule
