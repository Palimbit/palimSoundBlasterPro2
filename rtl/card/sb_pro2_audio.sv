// SPDX-License-Identifier: GPL-3.0-or-later
// Sound Blaster Pro 2 digital output mix: digitized voice, FM and the CD
// input, each scaled by its mixer level, summed, scaled by the master level
// and saturated. Behavioural. The level curve and the unit relation between
// the sources are assumptions (docs/pro2/card.md); no filter is applied here,
// and the line and microphone inputs have no source in this card yet.
// The CD input is the host's 16-bit stereo CD audio, taken at each output
// sample (held value).
module sb_pro2_audio #(parameter integer CLOCK_HZ=50000000,PCM_HZ=48000)(
    input wire clk,reset_n,enabled,
    input wire [7:0] voice_left,voice_right,    // unsigned DAC codes
    input wire voice_mute,                      // DSP speaker off
    input wire signed [15:0] fm_left,fm_right,
    input wire signed [15:0] cd_left,cd_right,
    input wire [5:0] voice_volume,fm_volume,cd_volume,master_volume,  // {left,right}, 0..7
    output reg valid,
    output reg signed [15:0] audio_left,audio_right,
    output reg clipped
);
    // Gain of a mixer level in Q15. Creative: 0 is -46 dB, 7 is 0 dB, steps of
    // about 4 dB. Taken as -46, -24, -20, -16, -12, -8, -4, 0 dB.
    function automatic [16:0] gain(input [2:0] level);
        case(level)
            3'd0:gain=17'd164;  3'd1:gain=17'd2067; 3'd2:gain=17'd3277; 3'd3:gain=17'd5193;
            3'd4:gain=17'd8231; 3'd5:gain=17'd13045;3'd6:gain=17'd20675;default:gain=17'd32768;
        endcase
    endfunction
    function automatic signed [16:0] scale(input signed [16:0] sample,input [16:0] g);
        reg signed [34:0] product;
        begin product=sample*$signed({1'b0,g});scale=17'(product>>>15);end
    endfunction
    function automatic signed [15:0] saturate(input signed [16:0] v);
        saturate=(v>17'sd32767) ? 16'sd32767 : (v<-17'sd32768) ? -16'sd32768 : v[15:0];
    endfunction
    // Exact mean output rate without a generated clock.
    reg [$clog2(CLOCK_HZ)-1:0] phase=0;
    wire tick=phase>=CLOCK_HZ-PCM_HZ;
    always @(posedge clk)begin
        if(!reset_n || !enabled)phase<=0;
        else if(tick)phase<=phase+PCM_HZ-CLOCK_HZ;
        else phase<=phase+PCM_HZ;
    end
    // The speaker switch is sampled once per clock before the voice scaling.
    reg muted=1;
    always @(posedge clk)muted<=voice_mute;
    wire signed [16:0] vl=muted ? 17'sd0 : $signed({voice_left[7]^1'b1,voice_left[7]^1'b1,voice_left[6:0],8'h00});
    wire signed [16:0] vr=muted ? 17'sd0 : $signed({voice_right[7]^1'b1,voice_right[7]^1'b1,voice_right[6:0],8'h00});
    reg signed [16:0] voice_l,voice_r,synth_l,synth_r,disc_l,disc_r;
    reg signed [18:0] sum_l,sum_r;
    reg stage1,stage2;
    wire signed [18:0] wide_l=19'(voice_l)+19'(synth_l)+19'(disc_l),wide_r=19'(voice_r)+19'(synth_r)+19'(disc_r);
    // A source sum beyond 17 bits is limited before the master level.
    function automatic signed [16:0] limit17(input signed [18:0] v);
        limit17=(v>19'sd65535) ? 17'sd65535 : (v<-19'sd65536) ? -17'sd65536 : v[16:0];
    endfunction
    wire signed [16:0] out_l=scale(limit17(sum_l),gain(master_volume[5:3]));
    wire signed [16:0] out_r=scale(limit17(sum_r),gain(master_volume[2:0]));
    always @(posedge clk)begin
        valid<=0;
        if(!reset_n || !enabled)begin
            stage1<=0;stage2<=0;audio_left<=0;audio_right<=0;clipped<=0;
            voice_l<=0;voice_r<=0;synth_l<=0;synth_r<=0;disc_l<=0;disc_r<=0;sum_l<=0;sum_r<=0;
        end else begin
            stage1<=tick;stage2<=stage1;
            if(tick)begin
                voice_l<=scale(vl,gain(voice_volume[5:3]));voice_r<=scale(vr,gain(voice_volume[2:0]));
                synth_l<=scale(17'(fm_left),gain(fm_volume[5:3]));synth_r<=scale(17'(fm_right),gain(fm_volume[2:0]));
                disc_l<=scale(17'(cd_left),gain(cd_volume[5:3]));disc_r<=scale(17'(cd_right),gain(cd_volume[2:0]));
            end
            if(stage1)begin sum_l<=wide_l;sum_r<=wide_r;end
            if(stage2)begin
                audio_left<=saturate(out_l);audio_right<=saturate(out_r);valid<=1;
                clipped<=out_l>17'sd32767 || out_l<-17'sd32768 || out_r>17'sd32767 || out_r<-17'sd32768;
            end
        end
    end
endmodule
