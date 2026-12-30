// SPDX-License-Identifier: GPL-3.0-or-later
// Adapted from Palimbit/OlivettiPCS86, commit 49ba3189dc6f9819de251aaa0f8ae1b090c6faa1.
// Original path: tests/platform/pcs86_card_audio_compare_tb.sv; module names made platform-neutral.
`timescale 1ns/1ps
module sb_audio_pcm_compare_tb;
 reg clk=0;always #10 clk=~clk;
 reg reset_n=0,enabled=1,mute=1;
 reg [7:0] dac_code=128;
 reg signed [31:0] opl_volts=0,cms_left_volts=0,cms_right_volts=0;
 reg [1:0] volume_setting=3;
 wire ov,nv,oc,nc,ofault,nfault,oi,ni;
 wire signed [15:0] ol,orr,nl,nr;
 wire [31:0] oframe,nframe,otag,ntag;
 sb_audio_economy old_path(.clk(clk),.reset_n(reset_n),.enabled(enabled),.dac_code(dac_code),.mute(mute),
  .opl_volts(opl_volts),.cms_left_volts(cms_left_volts),.cms_right_volts(cms_right_volts),.volume_setting(2'd3),
  .valid(ov),.pcm_clipped(oc),.fault(ofault),.intermediate_clip(oi),.pcm_left(ol),.pcm_right(orr),.pcm_frame(oframe),.pcm_source_tag(otag));
 sb_audio_pcm new_path(.clk(clk),.reset_n(reset_n),.enabled(enabled),.dac_code(dac_code),.mute(mute),
  .opl_volts(opl_volts),.cms_left_volts(cms_left_volts),.cms_right_volts(cms_right_volts),.volume_setting(volume_setting),
  .valid(nv),.pcm_clipped(nc),.fault(nfault),.intermediate_clip(ni),.pcm_left(nl),.pcm_right(nr),.pcm_frame(nframe),.pcm_source_tag(ntag));
 integer source=1,hz=750,volume=3,fd,phase=0,updates=0,old_count=0,new_count=0;
 reg [31:0] last_otag=0,last_ntag=0;
 real wave,opl_amplitude=0.1;
 integer dac_amplitude=100;
 initial begin
  if($value$plusargs("SOURCE=%d",source))begin end
  if($value$plusargs("HZ=%d",hz))begin end
  if($value$plusargs("VOLUME=%d",volume))begin end
  if($value$plusargs("DAC_AMPLITUDE=%d",dac_amplitude))begin end
  if($value$plusargs("OPL_AMPLITUDE=%f",opl_amplitude))begin end
  volume_setting=volume;
  fd=$fopen("pcm.csv","w");$fwrite(fd,"path,frame,tag,left,right,clip\n");
  repeat(5)@(negedge clk);reset_n=1;
  while(old_count<4096 || new_count<4096)begin
   @(negedge clk);
   phase=phase+48000;
   if(phase>=50000000)begin
    phase=phase-50000000;
    wave=$sin(6.283185307179586*hz*updates/48000.0);updates=updates+1;
    mute=source!=0 && source!=3;
    dac_code=$rtoi(128+dac_amplitude*wave);
    opl_volts=(source==1 || source==3)?$rtoi(opl_amplitude*268435456.0*wave):0;
    cms_left_volts=(source==2 || source==3)?$rtoi((-0.2+0.1*wave)*268435456.0):0;
    cms_right_volts=(source==2 || source==3)?$rtoi((-0.2-0.05*wave)*268435456.0):0;
   end
   if(ofault || nfault || oi || ni)$fatal(1,"audio protocol/intermediate overflow");
   if(ov)begin
    if(oframe!=old_count || (old_count>0 && otag-last_otag!=32))$fatal(1,"reference cadence/tag");
    $fwrite(fd,"old,%0d,%0d,%0d,%0d,%0d\n",oframe,otag,ol,orr,oc);old_count++;last_otag=otag;
   end
   if(nv)begin
    if(nframe!=new_count || (new_count>0 && ntag-last_ntag!=32))$fatal(1,"compact cadence/tag");
    $fwrite(fd,"new,%0d,%0d,%0d,%0d,%0d\n",nframe,ntag,nl,nr,nc);new_count++;last_ntag=ntag;
   end
  end
  $fclose(fd);
  $display("PASS AUDIO COMPARE source=%0d Hz=%0d volume=%0d old=%0d new=%0d",source,hz,volume,old_count,new_count);$finish;
 end
 initial begin #200000000;$fatal(1,"timeout");end
endmodule
