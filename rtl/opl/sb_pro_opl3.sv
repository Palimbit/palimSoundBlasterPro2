// SPDX-License-Identifier: GPL-3.0-or-later
// Sound Blaster Pro 2 FM: single-clock port adapter and stereo PCM output for
// the pinned gtaylormb/opl3_fpga channels (LGPL-3.0-or-later, prepared by
// tools/prepare_opl3.py). Follows rtl/opl/adlib/cpu_pcs86_adlib_byte.sv.
//
// Ports: 388h-38Bh and base+0..base+3 reach the four chip addresses; base+8
// and base+9 reach addresses 0 and 1. Address 0 reads the status; the others
// read FFh, as the upstream host interface does. The status keeps bits 4..0
// at 0, which is how software tells this chip from a YM3812 (06h).
module sb_pro_opl3
 import opl3_pkg::*;
#(parameter integer CLOCK_HZ=50000000)(
 input wire clk,reset_n,enabled,
 input wire [15:0] io_base,io_addr,
 input wire io_read,io_write,
 input wire [7:0] io_wdata,
 output wire io_selected,
 output reg [7:0] io_rdata,
 output wire signed [15:0] pcm_left,pcm_right,
 output wire pcm_valid
);
 wire [15:0] offset=io_addr-io_base;
 wire at_388=io_addr[15:2]==14'h00e2;
 wire at_base=offset[15:2]==0;
 wire at_fm=offset==16'h8 || offset==16'h9;
 assign io_selected=enabled && (at_388 || at_base || at_fm);
 wire [1:0] chip_addr=at_388?io_addr[1:0]:at_base?offset[1:0]:{1'b0,offset[0]};
 wire wr=reset_n && io_selected && io_write && !io_read;
 reg [7:0] index=0;reg bank=0;
 // Upstream register memories have initial values but no reset input: write
 // zero to both banks on every machine reset or enable change.
 reg [9:0] clear_index=0;reg clearing=1,enabled_old=0;
 wire active=reset_n && enabled && !clearing;
 wire data_write=wr && active && chip_addr[0];
 wire [7:0] timer_status;
 // The timers and their control live in register bank 0 only.
 pcs86_adlib_timers #(.CLOCK_HZ(CLOCK_HZ)) timers(.clk(clk),.reset_n(active),
  .write_valid(data_write && !bank),.address(index),.data(io_wdata),.status(timer_status));
 always @* begin
  io_rdata=8'hff;
  if(io_selected && active && chip_addr==0)io_rdata={timer_status[7:5],5'b00000};
 end
 opl3_reg_wr_t registers;
 always @* begin
  registers='0;
  if(reset_n && clearing)begin
   registers.valid=1;registers.bank_num=clear_index[8];
   registers.address=clear_index[7:0];registers.data=0;
  end else if(data_write)begin
   registers.valid=1;registers.bank_num=bank;registers.address=index;registers.data=io_wdata;
  end
 end
 always @(posedge clk)begin
  enabled_old<=enabled;
  if(!reset_n || enabled!=enabled_old)begin
   index<=0;bank<=0;clearing<=1;clear_index<=0;
  end else begin
   if(clearing)begin
    if(clear_index==511)clearing<=0;else clear_index<=clear_index+1'b1;
   end
   if(wr && active && !chip_addr[0])begin index<=io_wdata;bank<=chip_addr[1];end
  end
 end
 // Exact rational mean sample rate: 14,318,180/288 = 3,579,545/72 Hz. No
 // generated clock and no asynchronous register/audio crossing.
 localparam [63:0] SAMPLE_MOD=64'd72*CLOCK_HZ;
 reg [$clog2(SAMPLE_MOD)-1:0] sample_phase=0;
 wire sample_enable=sample_phase>=SAMPLE_MOD-3579545;
 always @(posedge clk)begin
  if(!active)sample_phase<=0;
  else if(sample_enable)sample_phase<=sample_phase+3579545-SAMPLE_MOD;
  else sample_phase<=sample_phase+3579545;
 end
 wire sample_ready;wire signed [DAC_OUTPUT_WIDTH-1:0] sample_l,sample_r;
 channels synth(.clk(clk),.reset(!active),.clk_dac(clk),.opl3_reg_wr(registers),
  .sample_clk_en(active && sample_enable),.sample_valid(sample_ready),
  .sample_l(sample_l),.sample_r(sample_r));
 reg signed [15:0] held_left=0,held_right=0;
 always @(posedge clk)begin
  if(!active)begin held_left<=0;held_right<=0;end
  else if(sample_ready)begin held_left<=sample_l;held_right<=sample_r;end
 end
 assign pcm_left=active?held_left:16'sd0;
 assign pcm_right=active?held_right:16'sd0;
 assign pcm_valid=active && sample_ready;
endmodule
