// SPDX-License-Identifier: GPL-3.0-or-later
// Adapted from Palimbit/OlivettiPCS86, commit 49ba3189dc6f9819de251aaa0f8ae1b090c6faa1.
// Original path: tests/platform/pcs86_card_pcm_output_tb.sv; module names made platform-neutral.
`timescale 1ns/1ps
module sb_pcm_output_tb #(parameter integer PCM_HZ=48000);
 reg clk=0;always #5 clk=~clk;
 reg reset_n=0,enabled=1,sample_enable=0;
 reg signed [31:0] left_volts=0,right_volts=0;
 reg [1:0] volume_setting=3;
 wire ready,valid,clip_left,clip_right,clipped;
 wire signed [15:0] left,right;
 sb_pcm_output #(.PCM_HZ(PCM_HZ)) dut(.*);
 longint signed dl=0,dr=0,el,er,vl,vr,ql,qr;
 integer checks=0,shift,seed=32'h193e4012;
 function automatic longint signed floor4096(input longint signed n);
   longint signed divisor;begin
   divisor=PCM_HZ==96000?8192:4096;
   floor4096=n>=0?n/divisor:-((-n+divisor-1)/divisor);end
 endfunction
 function automatic longint signed quantize(input longint signed n,input integer s);
   longint signed mag;begin mag=n<0?-n:n;
   quantize=(mag+(64'sd1<<(s-1)))/(64'sd1<<s);if(n<0)quantize=-quantize;end
 endfunction
 task step(input integer l,input integer r,input integer volume,input bit fire);
   begin
    @(negedge clk);left_volts=l;right_volts=r;volume_setting=volume;sample_enable=fire;
    el=64'(l)*256-dl;er=64'(r)*256-dr;shift=21+3-volume;
    ql=volume==0?0:quantize(el,shift);qr=volume==0?0:quantize(er,shift);
    vl=ql>32767?32767:ql< -32768?-32768:ql;vr=qr>32767?32767:qr< -32768?-32768:qr;
    @(posedge clk);#1;
    if(valid!==fire)$fatal(1,"sample cadence");
    if(fire)begin
      if($signed(left)!=vl || $signed(right)!=vr)$fatal(1,"PCM mismatch %0d/%0d expected %0d/%0d",left,right,vl,vr);
      if(clip_left!==(ql>32767 || ql< -32768) || clip_right!==(qr>32767 || qr< -32768))$fatal(1,"clipping flags");
      dl=dl+floor4096(el);dr=dr+floor4096(er);checks=checks+1;
    end
   end
 endtask
 initial begin
   repeat(3)@(posedge clk);@(negedge clk);reset_n=1;
   step(268435456,-268435456,1,1); // +/-1 V at quarter volume must not clip
   if(clipped || left!=8192 || right!= -8192)$fatal(1,"volume must precede clipping");
   for(integer i=0;i<10000;i++)step($random(seed),$random(seed),i%4,i%7!=0);
   @(negedge clk);reset_n=0;sample_enable=0;@(posedge clk);#1;dl=0;dr=0;
   if(valid || left!=0 || right!=0)$fatal(1,"reset");
   @(negedge clk);reset_n=1;
   for(integer i=0;i<(PCM_HZ==96000?131072:65536);i++)step(268435456,-268435456,3,1);
   if(left>1 || left< -1 || right>1 || right< -1 || clipped)$fatal(1,"DC removal");
   step(32'h7fffffff,32'h80000000,0,1);
   if(left!=0 || right!=0 || clipped)$fatal(1,"mute");
   @(negedge clk);enabled=0;@(posedge clk);#1;
   if(valid || ready || left!=0 || right!=0)$fatal(1,"disable");
   $display("PASS CARD PCM Hz=%0d checks=%0d DC=pass volume_before_clip=pass stereo=pass reset=pass",PCM_HZ,checks);$finish;
 end
endmodule
