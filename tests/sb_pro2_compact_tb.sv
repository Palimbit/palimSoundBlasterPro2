// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (c) 2026 rtzor (Palimbit).
// The small Pro 2 card (sb_pro2_compact_card, DSP program on palim_mcs51)
// beside sb_pro2_card (the same program on the reference 8051, module
// jt8051), each behind its own host. The DSP program, palim_mcs51, the
// reference 8051 and the FM chip come from outside this repository at run
// time. A host script (+script, one word a step) drives the ports of the
// card, serves its DMA requests and acknowledges its interrupts; each side
// writes what its host saw to a file and tools/test_pro2_compact.py
// compares the two and checks the values the documents give.
// Step word, [31:28]: 1 write [7:0] to the DSP when it takes it, 2 read a DSP
// byte when there is one, 3 wait [23:0] microseconds, 4 write [7:0] to port
// [19:8], 5 set the converter's sample, 7 wait until the card has asked for
// [7:0] interrupts since the start, 8 read port [19:8], 9 write the output
// levels, 10 write the largest output of the next [23:0] microseconds,
// 11 bytes given to DMA from [7:0] in steps of [15:8], 12 write whether port
// [19:8] is the card's, 13 DMA direction ([0]: card to memory), 0 end.
`timescale 1ns/1ps
module sb_pro2_compact_side #(parameter REFERENCE=0)(input wire clk,input wire start,output reg done);
 reg [7:0] rom[0:4095];reg [31:0] script[0:8191];reg [31:0] crc=0;
 reg [1023:0] romfile,scriptfile,logfile;integer fd,i,step=0,wait_n=0,now=0;
 initial begin
  for(i=0;i<8192;i=i+1)script[i]=32'd0;
  if($value$plusargs("rom=%s",romfile))$readmemh(romfile,rom);
  if($value$plusargs("script=%s",scriptfile))$readmemh(scriptfile,script);
  if(!$value$plusargs("crc=%h",crc))crc=0;
  if(!$value$plusargs(REFERENCE?"reference=%s":"core=%s",logfile))logfile=REFERENCE?"reference.log":"core.log";
  fd=$fopen(logfile,"w");done=0;
 end
 reg [15:0] io_addr=0;reg io_read=0,io_write=0;reg [7:0] io_wdata=0,adc=8'h80,dma_next=0,dma_step=8'd1;
 reg dma_ack=0,dma_record=0,ready=0;integer noprogram=0;
 initial if(!$value$plusargs("noprogram=%d",noprogram))noprogram=0;
 wire [7:0] io_rdata,dma_rdata,dac_l,dac_r;wire io_selected,dma_req,irq,overrun,mute;
 wire signed [15:0] out_l,out_r;
 // Power-on: the DSP program goes in, then the card is let go. Both sides
 // take the same number of clocks.
 integer k=0;reg up=0,loading=0,loaded=0;wire [11:0] at=12'(k-10);
 always @(posedge clk)if(start&&!ready)begin
  k<=k+1;
  if(k==2)up<=1;
  loading<=k>=9&&k<9+4096;
  if(k==4110)loaded<=1;
  if(k==4900)ready<=1;
 end
 generate if(REFERENCE)begin:card
  wire signed [15:0] audio_left,audio_right;
  sb_pro2_card #(.CLOCK_HZ(48000000),.BANKS(1),.INTEL_RAM(0)) u(.clk(clk),.reset_n(up),.cold_reset(!loaded),
   .card_enabled(1'b1),.requested_bank(1'b0),.gameport_enabled(1'b0),.active_card(),.active_bank(),.configuration_pending(),
   .load_start(k==8),.load_bank(1'b0),.load_write(loading),.load_finish(k==10+4096),.load_abort(1'b0),
   .load_addr({1'b0,at}),.load_data(rom[at]),.load_expected_crc32(crc),.busy(),.load_error(),.bank_valid(),.bytes_loaded(),
   .io_base(16'h0220),.io_addr(io_addr),.io_read(io_read),.io_write(io_write),.io_wdata(io_wdata),
   .io_selected(io_selected),.io_rdata(io_rdata),.dma_req(dma_req),.irq(irq),.dma_ack(dma_ack),.dma_from_device(dma_record),
   .dma_data(dma_next),.adc_sample(adc),.dma_rdata(dma_rdata),.midi_rx(1'b1),.midi_tx(),.mailbox_overrun(overrun),
   .buttons_n(4'hf),.axis_connected(4'd0),.axis_ticks(96'd0),.cd_left(16'sd0),.cd_right(16'sd0),
   .input_source(),.mic_volume(),.cd_volume(),.line_volume(),.input_filter_high(),.input_filter_bypass(),
   .output_filter_bypass(),.stereo(),.record_stereo(),.adc_read_n(),.audio_valid(),.audio_clipped(),
   .audio_left(audio_left),.audio_right(audio_right));
  assign dac_l=u.voice_left,dac_r=u.voice_right,mute=u.dac_mute,out_l=audio_left,out_r=audio_right;
 end else begin:card
  wire signed [15:0] voice_left,voice_right,fm_left,fm_right;
  sb_pro2_compact_card #(.CLOCK_HZ(48000000),.OPL_COMPACT(2)) u(.clk(clk),.reset_n(up),
   .program_write(loading),.program_addr(at),.program_data(rom[at]),.program_valid(loaded&&noprogram==0),
   .io_base(16'h0220),.io_addr(io_addr),.io_read(io_read),.io_write(io_write),.io_wdata(io_wdata),
   .io_selected(io_selected),.io_rdata(io_rdata),.dma_req(dma_req),.irq(irq),.dma_ack(dma_ack),.dma_from_device(dma_record),
   .dma_data(dma_next),.adc_sample(adc),.dma_rdata(dma_rdata),.midi_rx(1'b1),.midi_tx(),.mailbox_overrun(overrun),
   .stereo(),.dac_left(dac_l),.dac_right(dac_r),
   .voice_left(voice_left),.voice_right(voice_right),.fm_left(fm_left),.fm_right(fm_right));
  wire signed [16:0] sum_l=voice_left+fm_left,sum_r=voice_right+fm_right;
  assign out_l=(sum_l>17'sd32767) ? 16'sh7fff : (sum_l<-17'sd32768) ? 16'sh8000 : sum_l[15:0];
  assign out_r=(sum_r>17'sd32767) ? 16'sh7fff : (sum_r<-17'sd32768) ? 16'sh8000 : sum_r[15:0];
  assign mute=u.p2[0];
 end endgenerate
 function automatic integer size(input signed [15:0] v);size=v<0?-v:v;endfunction
 reg [7:0] lq=8'h80,rq=8'h80;reg mq=1,irq_q=0;integer sub=0,dma_wait=0,irq_wait=0,phase=0,irqs=0,peak_l=0,peak_r=0;
 wire [31:0] s=script[step];
 always @(posedge clk)if(ready)begin
  now<=now+1;
  io_read<=0;io_write<=0;dma_ack<=0;
  lq<=dac_l;rq<=dac_r;mq<=mute;irq_q<=irq;
  if(dac_l!==lq||dac_r!==rq)$fdisplay(fd,"VOICE %02x %02x %0d",dac_l,dac_r,now);
  if(mute!==mq)$fdisplay(fd,"MUTE %b %0d",mute,now);
  if(irq&&!irq_q)irqs<=irqs+1;
  if(overrun)$fdisplay(fd,"OVERRUN %0d",now);
  if(size(out_l)>peak_l)peak_l<=size(out_l);
  if(size(out_r)>peak_r)peak_r<=size(out_r);
  // DMA: acknowledge 96 clocks after the request.
  if(dma_req&&!dma_ack)begin
   dma_wait<=dma_wait+1;
   if(dma_wait==95)begin
    dma_ack<=1;dma_wait<=0;
    if(dma_record)$fdisplay(fd,"RECORD %02x %0d",dma_rdata,now);
    else begin $fdisplay(fd,"DMA %02x %0d",dma_next,now);end
   end
  end else dma_wait<=0;
  if(dma_ack&&!dma_record)dma_next<=dma_next+dma_step;
  if(sub!=0)sub<=sub-1;
  else if(irq&&phase==0&&irq_wait<200)begin
   // Interrupt: read the status port 200 clocks after the request.
   irq_wait<=irq_wait+1;
   if(irq_wait==0)$fdisplay(fd,"IRQ %0d",now);
   if(irq_wait==199)begin io_addr<=16'h022e;io_read<=1;irq_wait<=0;sub<=3;end
  end else case(s[31:28])
   4'd1:case(phase)
    0:begin io_addr<=16'h022c;io_read<=1;phase<=1;end
    1:begin if(!io_rdata[7])begin io_write<=1;io_wdata<=s[7:0];phase<=2;sub<=24;$fdisplay(fd,"CMD %02x %0d",s[7:0],now);end
            else if(wait_n>4000)begin $fdisplay(fd,"CMD timeout %0d",now);phase<=0;step<=8191;end
            else begin phase<=0;sub<=24;wait_n<=wait_n+1;end end
    default:begin phase<=0;step<=step+1;wait_n<=0;end
   endcase
   4'd2:case(phase)
    0:begin io_addr<=16'h022e;io_read<=1;phase<=1;wait_n<=wait_n+1;end
    1:begin if(io_rdata[7])begin io_addr<=16'h022a;io_read<=1;phase<=2;end
            else if(wait_n>10000)begin $fdisplay(fd,"READ timeout %0d",now);phase<=0;step<=8191;end
            else begin phase<=0;sub<=24;end end
    default:begin $fdisplay(fd,"READ %02x %0d",io_rdata,now);phase<=0;step<=step+1;wait_n<=0;sub<=24;end
   endcase
   4'd3:begin sub<=s[23:0]*48;step<=step+1;end
   4'd4:begin io_addr<={4'd0,s[19:8]};io_wdata<=s[7:0];io_write<=1;step<=step+1;sub<=3;end
   4'd5:begin adc<=s[7:0];step<=step+1;end
   4'd7:begin wait_n<=wait_n+1;if(irqs>=s[7:0])begin step<=step+1;wait_n<=0;end else if(wait_n>4000000)begin $fdisplay(fd,"IRQ timeout %0d",now);step<=8191;end end
   4'd8:case(phase)
    0:begin io_addr<={4'd0,s[19:8]};io_read<=1;phase<=1;end
    default:begin $fdisplay(fd,"IN %03x %02x %0d",s[19:8],io_rdata,now);phase<=0;step<=step+1;sub<=3;end
   endcase
   4'd9:begin $fdisplay(fd,"LEVEL %0d %0d %0d",out_l,out_r,now);step<=step+1;end
   4'd10:case(phase)
    0:begin peak_l<=0;peak_r<=0;sub<=s[23:0]*48;phase<=1;end
    default:begin $fdisplay(fd,"PEAK %0d %0d %0d",peak_l,peak_r,now);phase<=0;step<=step+1;end
   endcase
   4'd11:begin dma_next<=s[7:0];dma_step<=s[15:8];step<=step+1;end
   4'd12:case(phase)
    0:begin io_addr<={4'd0,s[19:8]};phase<=1;end
    default:begin $fdisplay(fd,"MAP %03x %b %0d",s[19:8],io_selected,now);phase<=0;step<=step+1;end
   endcase
   4'd13:begin dma_record<=s[0];step<=step+1;end
   default:if(!done)begin done<=1;$fclose(fd);end
  endcase
 end
endmodule

module sb_pro2_compact_tb;
 reg clk=0,start=0;integer only=0;
 always #5 clk=~clk;
 wire done_a,done_b;
 generate
  if(1)begin:a sb_pro2_compact_side #(.REFERENCE(0)) side(.clk(clk),.start(start),.done(done_a));end
`ifdef NO_REFERENCE
  assign done_b=1;
`else
  if(1)begin:b sb_pro2_compact_side #(.REFERENCE(1)) side(.clk(clk),.start(start),.done(done_b));end
`endif
 endgenerate
 initial begin
  repeat(8)@(posedge clk);
  start<=1;
  wait(done_a&&done_b);
  $finish;
 end
endmodule
