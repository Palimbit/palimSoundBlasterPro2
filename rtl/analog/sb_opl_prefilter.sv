// SPDX-License-Identifier: GPL-3.0-or-later
// Mono OPL contribution already including shared load and the mix pole.
// Input is Q28 equivalent volts; PCM-to-physical-volts scaling remains external.
module sb_opl_prefilter #(parameter integer CLOCK_HZ=50000000,OUTPUT_HZ=384000)(
    input wire clk,reset_n,enabled,input wire signed [31:0] source_volts,
    output reg signed [31:0] mixed_volts,output reg valid,overrun,clipped
);
    localparam integer FAST_HZ=1536000,RATIO=FAST_HZ/OUTPUT_HZ;
    initial begin
        if(CLOCK_HZ!=50000000 && CLOCK_HZ!=28125000)$error("supported OPL clock");
        if(OUTPUT_HZ!=192000 && OUTPUT_HZ!=384000)$error("supported OPL grid");
    end
    wire signed [31:0] fast_volts;wire fast_valid;wire [15:0] fast_cycles;
    sb_audio_fast_aperture #(.CLOCK_HZ(CLOCK_HZ),.OUTPUT_HZ(FAST_HZ)) aperture(
        .clk(clk),.reset_n(reset_n),.enabled(enabled),.source_left(source_volts),.source_right(32'sd0),
        .left(fast_volts),.right(),.valid(fast_valid),.window_cycles(fast_cycles));
    `include "sb_opl_prefilter_coeffs.svh"
    reg signed [31:0] state[0:1],next_state[0:1],held,pending_volts;
    reg busy,long_period,publish,job_clipped,group_clipped,pending_clipped;
    reg [2:0] slot,delay_count;reg row;reg [$clog2(RATIO)-1:0] phase;
    reg signed [67:0] accumulator;
    wire [1:0] selected=source_index(slot);
    wire signed [31:0] operand=selected==2?held:state[selected];
    wire signed [63:0] product=operand*coefficient(slot,long_period);
    wire signed [67:0] total=accumulator+{{4{product[63]}},product};
    wire signed [67:0] rounded=total>=0 ? (total+68'sd536870912)>>>30 : -(((-total)+68'sd536870912)>>>30);
    wire overflow=rounded>68'sd2147483647 || rounded< -68'sd2147483648;
    wire signed [31:0] limited=rounded>68'sd2147483647 ? 32'sh7fffffff : rounded< -68'sd2147483648 ? 32'sh80000000 : rounded[31:0];
    always @(posedge clk)begin
        valid<=0;
        if(!reset_n || !enabled)begin
            busy<=0;long_period<=0;publish<=0;job_clipped<=0;group_clipped<=0;pending_clipped<=0;
            slot<=0;row<=0;phase<=0;accumulator<=0;held<=0;pending_volts<=0;delay_count<=0;mixed_volts<=0;overrun<=0;clipped<=0;
            for(integer i=0;i<2;i++)begin state[i]<=0;next_state[i]<=0;end
        end else begin
            // Publication is delayed five clocks to match the existing CMS branch.
            if(delay_count!=0)begin
                delay_count<=delay_count-1'b1;
                if(delay_count==1)begin mixed_volts<=pending_volts;clipped<=pending_clipped;valid<=1;end
            end
            if(fast_valid && busy)overrun<=1;
            if(fast_valid && !busy)begin
                held<=fast_volts;long_period<=fast_cycles==CLOCK_HZ/FAST_HZ+1;
                publish<=phase==RATIO-1;phase<=phase==RATIO-1?0:phase+1'b1;
                busy<=1;slot<=0;row<=0;accumulator<=0;job_clipped<=0;
            end else if(busy)begin
                if(slot==5)begin
                    for(integer i=0;i<2;i++)state[i]<=next_state[i];busy<=0;
                    if(publish)begin
                        if(delay_count!=0)overrun<=1;
                        pending_volts<=next_state[1];pending_clipped<=group_clipped || job_clipped;
                        delay_count<=5;group_clipped<=0;
                    end else group_clipped<=group_clipped || job_clipped;
                end else begin
                    slot<=slot+1'b1;
                    if(slot==1 || slot==4)begin
                        next_state[row]<=limited;row<=1;job_clipped<=job_clipped || overflow;accumulator<=0;
                    end else accumulator<=total;
                end
            end
        end
    end
endmodule
