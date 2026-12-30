// SPDX-License-Identifier: GPL-3.0-or-later
// Exact-duration ideal DAC/filter/mute/mix branch, Q28 volts, Q30 matrices.
// Eight registered jobs absorb event/grid collisions. No clock-domain crossing.
// Observe raw MCU P1 and mute P2.0, not the already-muted public PCM value.
module sb_dsp_event_filter #(parameter integer CLOCK_HZ=50000000,OUTPUT_HZ=384000)(
    input wire clk,reset_n,enabled,input wire [7:0] dac_code,input wire mute,
    output reg signed [31:0] mixed_volts,output reg [31:0] frame_tag,
    output reg valid,overrun,clipped
);
    localparam integer FAST_HZ=1536000,RATIO=FAST_HZ/OUTPUT_HZ;
    initial begin
        if(CLOCK_HZ!=50000000 && CLOCK_HZ!=28125000)$error("supported DSP event clock");
        if(OUTPUT_HZ!=192000 && OUTPUT_HZ!=384000)$error("supported DSP event grid");
    end
    `include "sb_dsp_event_coeffs.svh"
    reg [31:0] phase,next_tag;reg [$clog2(RATIO)-1:0] out_phase;
    reg [5:0] age;reg [7:0] previous_code;reg previous_mute;
    wire boundary=phase>=CLOCK_HZ-FAST_HZ;
    wire changed=dac_code!=previous_code || mute!=previous_mute;
    wire publication=boundary && out_phase==RATIO-1;
    reg [47:0] queue[0:7];reg [3:0] count;
    reg [1:0] pushes;reg [47:0] first_job,second_job;
    // Job: {publication tag, interval clocks, raw DAC code, mute, publish}.
    always @* begin
        pushes=0;first_job=0;second_job=0;
        if(changed && age!=0)begin
            pushes=1;first_job={32'd0,age,previous_code,previous_mute,1'b0};
        end
        if(boundary)begin
            if(pushes==0)first_job={next_tag,(changed?6'd1:age+6'd1),dac_code,mute,publication};
            else second_job={next_tag,6'd1,dac_code,mute,publication};
            pushes=pushes+1'b1;
        end
    end
    reg busy,held_mute,publish;reg [5:0] duration;reg [3:0] slot;reg [1:0] row;
    reg [31:0] held_tag;reg signed [31:0] held,state[0:2],next_state[0:2];
    reg signed [67:0] accumulator;reg job_clipped,group_clipped;
    wire pop=!busy && count!=0;
    wire [4:0] remaining={1'b0,count}-(pop?5'd1:5'd0);
    wire [4:0] resulting=remaining+{3'd0,pushes};
    wire [1:0] selected=source_index(slot);
    wire signed [31:0] operand=selected==3?held:state[selected];
    wire signed [63:0] product=operand*coefficient(held_mute,duration,slot);
    wire signed [67:0] total=accumulator+{{4{product[63]}},product};
    wire signed [67:0] rounded=total>=0 ? (total+68'sd536870912)>>>30 : -(((-total)+68'sd536870912)>>>30);
    wire overflow=rounded>68'sd2147483647 || rounded< -68'sd2147483648;
    wire signed [31:0] limited=rounded>68'sd2147483647 ? 32'sh7fffffff : rounded< -68'sd2147483648 ? 32'sh80000000 : rounded[31:0];
    wire [39:0] scaled={32'd0,queue[0][9:2]}*40'd2912711;
    always @(posedge clk)begin
        valid<=0;
        if(!reset_n || !enabled)begin
            phase<=0;next_tag<=0;out_phase<=0;age<=0;previous_code<=0;previous_mute<=0;count<=0;
            busy<=0;held_mute<=0;publish<=0;duration<=0;slot<=0;row<=0;held_tag<=0;held<=0;
            accumulator<=0;job_clipped<=0;group_clipped<=0;mixed_volts<=0;frame_tag<=0;overrun<=0;clipped<=0;
            for(integer i=0;i<8;i++)queue[i]<=0;
            for(integer i=0;i<3;i++)begin state[i]<=0;next_state[i]<=0;end
        end else if(!overrun)begin
            phase<=boundary?phase+FAST_HZ-CLOCK_HZ:phase+FAST_HZ;
            previous_code<=dac_code;previous_mute<=mute;
            age<=boundary?0:changed?1:age+1'b1;
            if(boundary)begin
                out_phase<=out_phase==RATIO-1?0:out_phase+1'b1;
                if(publication)next_tag<=next_tag+1'b1;
            end
            if(resulting>8)overrun<=1;
            else begin
                count<=resulting[3:0];
                if(pop)begin
                    for(integer i=0;i<7;i++)queue[i]<=queue[i+1];queue[7]<=0;
                    duration<=queue[0][15:10];held<=$signed(scaled[31:0]);held_mute<=queue[0][1];
                    publish<=queue[0][0];held_tag<=queue[0][47:16];busy<=1;slot<=0;row<=0;accumulator<=0;job_clipped<=0;
                end
                if(pushes!=0)queue[remaining[2:0]]<=first_job;
                if(pushes==2)queue[remaining[2:0]+3'd1]<=second_job;
            end
            if(busy)begin
                if(slot==10)begin
                    for(integer i=0;i<3;i++)state[i]<=next_state[i];busy<=0;
                    if(publish)begin
                        mixed_volts<=next_state[2];frame_tag<=held_tag;valid<=1;
                        clipped<=group_clipped || job_clipped;group_clipped<=0;
                    end else group_clipped<=group_clipped || job_clipped;
                end else begin
                    slot<=slot+1'b1;
                    if(slot==2 || slot==5 || slot==9)begin
                        next_state[row]<=limited;row<=row+1'b1;job_clipped<=job_clipped || overflow;accumulator<=0;
                    end else accumulator<=total;
                end
            end
        end
    end
endmodule
