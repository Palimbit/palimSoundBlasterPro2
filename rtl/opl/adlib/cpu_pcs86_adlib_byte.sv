// SPDX-License-Identifier: GPL-3.0-or-later
// Single-clock, board-independent AdLib byte-bus adapter and mono PCM output.
// Synthesizer: pinned gtaylormb/opl2_fpga channels (LGPL-3.0-or-later).
module cpu_pcs86_adlib_byte
 import opl2_pkg::*;
#(parameter integer CLOCK_HZ=28125000)(
 input wire clk,reset_n,enabled,
 input wire [1:0] volume,
 input wire req_valid,req_io,req_write,req_inta,
 input wire [19:0] req_addr,input wire [7:0] req_data,
 output wire req_ready,rsp_valid,rsp_error,output wire [7:0] rsp_data,
 output wire next_valid,input wire next_ready,next_rsp,next_error,
 input wire [7:0] next_data,
 output wire signed [15:0] pcm,
 output wire pcm_valid
);
 // Decode even when disabled, giving an absent card's FF response without
 // falling through to a machine-specific unknown-I/O trap.
 wire selected=req_io && !req_inta && req_addr[19:1]==19'h001c4;
 reg pending=0;reg [7:0] response=0,address=0;
 reg [8:0] clear_index=0;reg clearing=1,enabled_old=0;
 wire active=reset_n && enabled && !clearing;
 wire admission=enabled==enabled_old && (!enabled || !clearing);
 wire accept=reset_n && req_valid && selected && !pending && admission;
 assign req_ready=reset_n && (selected?(!pending && admission):next_ready);
 assign rsp_valid=reset_n && (pending || next_rsp);
 assign rsp_error=!pending && next_error;
 assign rsp_data=pending?response:next_data;
 assign next_valid=reset_n && req_valid && !selected && !pending;
 wire [7:0] timer_status;
 wire bus_write=accept && enabled && req_write && req_addr[0];
 pcs86_adlib_timers #(.CLOCK_HZ(CLOCK_HZ)) timers(.clk(clk),.reset_n(active),
  .write_valid(bus_write),.address(address),.data(req_data),.status(timer_status));
 opl2_reg_wr_t registers;
 always @* begin
  registers='0;
  if(reset_n && clearing)begin
   registers.valid=1;registers.address=clear_index[7:0];registers.data=0;
  end else if(bus_write)begin
   registers.valid=1;registers.address=address;
   registers.data=req_data;
  end
 end
 always @(posedge clk)begin
  pending<=0;enabled_old<=enabled;
  if(!reset_n || enabled!=enabled_old)begin
   pending<=0;response<=0;address<=0;clearing<=1;clear_index<=0;
  end else begin
   // Upstream register RAMs have initialization but no reset input. Clear
   // their control registers on every machine reset or card-enable change.
   if(clearing)begin
    if(clear_index==255)clearing<=0;else clear_index<=clear_index+1'b1;
   end
   if(accept)begin
    pending<=1;
    response<=req_write?8'h00:(!active || req_addr[0]?8'hff:timer_status);
    if(enabled && req_write && !req_addr[0])address<=req_data;
   end
  end
 end
 // Exact rational mean sample rate: 3,579,545/72 Hz. No generated clock,
 // fractional pitch approximation or asynchronous register/audio crossing.
 // Use a 64-bit constant to avoid 32-bit multiplication overflow on reuse.
 localparam [63:0] SAMPLE_MOD=64'd72*CLOCK_HZ;
 reg [$clog2(SAMPLE_MOD)-1:0] sample_phase=0;
 wire sample_enable=sample_phase>=SAMPLE_MOD-3579545;
 always @(posedge clk)begin
  if(!active)sample_phase<=0;
  else if(sample_enable)sample_phase<=sample_phase+3579545-SAMPLE_MOD;
  else sample_phase<=sample_phase+3579545;
 end
 wire sample_ready;wire signed [DAC_OUTPUT_WIDTH-1:0] sample;
 channels synth(.clk(clk),.reset(!active),.clk_dac(clk),.opl2_reg_wr(registers),
  .sample_clk_en(active && sample_enable),.sample_valid(sample_ready),.sample(sample));
 reg signed [15:0] held_sample=0;
 always @(posedge clk)begin
  if(!active)held_sample<=0;
  else if(sample_ready)held_sample<=sample;
 end
 assign pcm=(!active || volume==3)?16'sd0:(held_sample >>> volume);
 assign pcm_valid=active && sample_ready;
endmodule
