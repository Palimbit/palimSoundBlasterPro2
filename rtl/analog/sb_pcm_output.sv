// SPDX-License-Identifier: GPL-3.0-or-later
// Adapted from Palimbit/OlivettiPCS86, commit 49ba3189dc6f9819de251aaa0f8ae1b090c6faa1.
// Original path: rtl/platform/pcs86_card_pcm_output.sv; module names made platform-neutral.
// Board-independent Q28 card mix to PCM16. No physical output-stage model.
// A cheap DC servo precedes level conversion: relying on a platform's later
// DC blocker would allow the unipolar DSP offset to clip BEFORE it is removed.
// Full scale is 1 equivalent volt, an integration level, not calibration.
// Volume 0/1/2/3 means mute/quarter/half/full; attenuation precedes clipping.
module sb_pcm_output #(parameter integer PCM_HZ=48000)(
 input wire clk,reset_n,enabled,sample_enable,
 input wire signed [31:0] left_volts,right_volts,
 input wire [1:0] volume_setting,
 output wire ready,
 output reg valid,clip_left,clip_right,
 output wire clipped,
 output reg signed [15:0] left,right
);
 localparam integer DC_SHIFT=PCM_HZ==96000?13:12;
 initial if(PCM_HZ!=48000 && PCM_HZ!=96000)$error("Supported PCM rates: 48/96 kHz");
 reg signed [39:0] dc_left=0,dc_right=0; // Q36, eight fractional guard bits
 wire signed [39:0] x_left={left_volts,8'b0},x_right={right_volts,8'b0};
 wire signed [40:0] e_left={x_left[39],x_left}-{dc_left[39],dc_left};
 wire signed [40:0] e_right={x_right[39],x_right}-{dc_right[39],dc_right};
 assign ready=reset_n && enabled;
 assign clipped=clip_left || clip_right;
 function automatic [16:0] convert(input signed [40:0] error,input [1:0] volume);
   reg signed [41:0] wide,magnitude,rounded,value;
   integer shift;
   begin
     wide={error[40],error};magnitude=wide<0?-wide:wide;
     shift=21+(3-volume); // Q36 -> PCM at +/-1 V, then digital volume
     rounded=(magnitude+(42'sd1<<(shift-1)))>>>shift;
     value=wide<0?-rounded:rounded;
     if(volume==0)convert=17'd0;
     else if(value>32767)convert={1'b1,16'h7fff};
     else if(value< -32768)convert={1'b1,16'h8000};
     else convert={1'b0,value[15:0]};
   end
 endfunction
 always @(posedge clk)begin
   valid<=0;
   if(!reset_n || !enabled)begin
     dc_left<=0;dc_right<=0;left<=0;right<=0;clip_left<=0;clip_right<=0;
   end else if(sample_enable)begin
     dc_left<=dc_left+(e_left>>>DC_SHIFT);
     dc_right<=dc_right+(e_right>>>DC_SHIFT);
     {clip_left,left}<=convert(e_left,volume_setting);
     {clip_right,right}<=convert(e_right,volume_setting);
     valid<=1;
   end
 end
endmodule
