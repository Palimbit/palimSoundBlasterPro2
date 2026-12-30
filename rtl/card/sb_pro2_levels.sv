// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (c) 2026 rtzor (Palimbit).
// Sound Blaster Pro 2 mixer levels on the digitized voice and the FM, each
// source kept apart: a source is scaled by its own level and then by the
// master level of its channel. The level curve is the one of sb_pro2_audio
// (docs/pro2/card.md): 0 is -46 dB, 1 to 7 are -24 dB to 0 dB in steps of
// 4 dB, as gains in Q15. A product is cut towards minus infinity. The DSP's
// speaker switch silences the voice only. No filter is applied.
// Two clocks from a source to its output; nothing else is timed here.
module sb_pro2_levels(
    input wire clk,
    input wire [7:0] voice_left,voice_right,    // unsigned DAC codes
    input wire voice_mute,                      // DSP speaker off
    input wire signed [15:0] fm,                // one chip, both channels
    input wire [5:0] voice_volume,fm_volume,master_volume,  // {left,right}, 0..7
    output wire signed [15:0] voice_out_left,voice_out_right,fm_out_left,fm_out_right
);
    function automatic signed [17:0] gain(input [2:0] level);
        case(level)
            3'd0:gain=18'sd164;  3'd1:gain=18'sd2067; 3'd2:gain=18'sd3277; 3'd3:gain=18'sd5193;
            3'd4:gain=18'sd8231; 3'd5:gain=18'sd13045;3'd6:gain=18'sd20675;default:gain=18'sd32768;
        endcase
    endfunction
    function automatic signed [17:0] code(input [7:0] v,input mute);
        code=mute ? 18'sd0 : $signed({{3{!v[7]}},v[6:0],8'h00});
    endfunction
    wire signed [17:0] master_left=gain(master_volume[5:3]),master_right=gain(master_volume[2:0]);
    // First product: the source by its own level. Second: by the master.
    reg signed [35:0] first[0:3],second[0:3];
    always @(posedge clk)begin
        first[0]<=code(voice_left,voice_mute)*gain(voice_volume[5:3]);
        first[1]<=code(voice_right,voice_mute)*gain(voice_volume[2:0]);
        first[2]<=$signed({{2{fm[15]}},fm})*gain(fm_volume[5:3]);
        first[3]<=$signed({{2{fm[15]}},fm})*gain(fm_volume[2:0]);
        second[0]<=$signed(first[0][32:15])*master_left;
        second[1]<=$signed(first[1][32:15])*master_right;
        second[2]<=$signed(first[2][32:15])*master_left;
        second[3]<=$signed(first[3][32:15])*master_right;
    end
    assign voice_out_left=second[0][30:15],voice_out_right=second[1][30:15];
    assign fm_out_left=second[2][30:15],fm_out_right=second[3][30:15];
endmodule
