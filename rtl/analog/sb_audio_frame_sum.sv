// SPDX-License-Identifier: GPL-3.0-or-later
// In-order join of three already-filtered Q28 contributions by sample index.
// A single buffer per source tolerates latency skew, not missing samples.
module sb_audio_frame_sum #(parameter integer TAG_BITS=32)(
    input wire clk,reset_n,enabled,
    input wire dsp_valid,opl_valid,cms_valid,
    input wire [TAG_BITS-1:0] dsp_tag,opl_tag,cms_tag,
    input wire signed [31:0] dsp_left,dsp_right,opl_left,opl_right,cms_left,cms_right,
    output wire dsp_ready,opl_ready,cms_ready,
    output reg valid,protocol_error,clipped,
    output reg [TAG_BITS-1:0] frame_tag,
    output reg signed [31:0] left,right
);
    reg [2:0] have;
    reg [TAG_BITS-1:0] tags[0:2],expected;
    reg signed [31:0] held_left[0:2],held_right[0:2];
    wire matching=tags[0]==expected && tags[1]==expected && tags[2]==expected;
    wire take=reset_n && enabled && !protocol_error && (&have) && matching;
    assign dsp_ready=reset_n && enabled && !protocol_error && (!have[0] || take);
    assign opl_ready=reset_n && enabled && !protocol_error && (!have[1] || take);
    assign cms_ready=reset_n && enabled && !protocol_error && (!have[2] || take);
    wire signed [33:0] sum_l={{2{held_left[0][31]}},held_left[0]}+{{2{held_left[1][31]}},held_left[1]}+{{2{held_left[2][31]}},held_left[2]};
    wire signed [33:0] sum_r={{2{held_right[0][31]}},held_right[0]}+{{2{held_right[1][31]}},held_right[1]}+{{2{held_right[2][31]}},held_right[2]};
    function automatic signed [31:0] limit(input signed [33:0] v);
        return v>34'sd2147483647 ? 32'sh7fffffff : v< -34'sd2147483648 ? 32'sh80000000 : v[31:0];
    endfunction
    always @(posedge clk)begin
        valid<=0;
        if(!reset_n || !enabled)begin
            have<=0;expected<=0;frame_tag<=0;left<=0;right<=0;protocol_error<=0;clipped<=0;
            for(integer i=0;i<3;i++)begin tags[i]<=0;held_left[i]<=0;held_right[i]<=0;end
        end else if(!protocol_error)begin
            if((dsp_valid && !dsp_ready) || (opl_valid && !opl_ready) || (cms_valid && !cms_ready) || ((&have) && !matching))protocol_error<=1;
            if(take)begin
                left<=limit(sum_l);right<=limit(sum_r);valid<=1;frame_tag<=expected;expected<=expected+1'b1;have<=0;
                clipped<=sum_l>34'sd2147483647 || sum_l< -34'sd2147483648 || sum_r>34'sd2147483647 || sum_r< -34'sd2147483648;
            end
            if(dsp_valid && dsp_ready)begin have[0]<=1;tags[0]<=dsp_tag;held_left[0]<=dsp_left;held_right[0]<=dsp_right;end
            if(opl_valid && opl_ready)begin have[1]<=1;tags[1]<=opl_tag;held_left[1]<=opl_left;held_right[1]<=opl_right;end
            if(cms_valid && cms_ready)begin have[2]<=1;tags[2]<=cms_tag;held_left[2]<=cms_left;held_right[2]<=cms_right;end
        end
    end
endmodule
