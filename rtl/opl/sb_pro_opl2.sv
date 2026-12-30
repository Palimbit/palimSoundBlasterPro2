// SPDX-License-Identifier: GPL-3.0-or-later
// FM of the Sound Blaster Pro 2 card with one YM3812 (OPL2): JTOPL2 by Jose
// Tejada Gomez, unmodified, in rtl/jtopl (GPL-3.0-or-later, see its LICENSE
// and config/jtopl2-dependency.json). See docs/pro2/opl2.md.
//
//  - Decode: 388h-38Bh, base+0..base+3, base+8 and base+9. The YM3812 has one
//    address input, A0; it takes bit 0 of the port. Base+2/3 and 38Ah/38Bh
//    therefore reach the same chip as base+0/1 and 388h/389h.
//  - A read with A0=0 returns the status register; a read with A0=1 reads FFh.
//  - The chip clock is 3.579545 MHz (315/88 MHz), made as a clock enable from
//    CLOCK_HZ (a whole number of kHz). A write is held until the next chip
//    clock and then given to the chip.
//  - The chip output is mono; the card feeds it to both channels.
//  - enabled=0 removes the chip from the bus and holds it in reset.
//  - COMPACT is passed to a JTOPL2 that has that parameter (a build of the
//    chip with memories in place of shift registers, same outputs); the
//    reset then lasts 128 chip clocks, more than one turn of the eighteen
//    operator slots. 0, the default, instantiates the chip without it.
module sb_pro_opl2 #(parameter integer CLOCK_HZ=50000000,COMPACT=0)(
    input wire clk,reset_n,enabled,
    input wire [15:0] io_base,io_addr,
    input wire io_read,io_write,
    input wire [7:0] io_wdata,
    output wire io_selected,
    output reg [7:0] io_rdata,
    output reg signed [15:0] pcm,
    output reg pcm_valid
);
    wire [15:0] offset=io_addr-io_base;
    wire at_388=io_addr[15:2]==14'h00e2;
    wire at_base=offset[15:2]==0;
    wire at_fm=offset==16'h8 || offset==16'h9;
    assign io_selected=enabled && (at_388 || at_base || at_fm);
    wire a0=io_addr[0];
    // Chip clock enable: 315,000/(88*CLOCK_HZ/1000) of the clock pulses.
    localparam integer CEN_STEP=315000,CEN_MODULUS=88*(CLOCK_HZ/1000);
    localparam integer PW=$clog2(CEN_MODULUS+CEN_STEP);
    reg [PW-1:0] phase=0;
    wire [PW:0] next_phase={1'b0,phase}+CEN_STEP[PW:0];
    wire cen=next_phase>=CEN_MODULUS[PW:0];
    // The chip reset lasts eight chip clocks (128 with COMPACT).
    localparam integer RB=COMPACT!=0 ? 7 : 3;
    reg [RB:0] reset_count=0;
    wire chip_reset=!reset_n || !enabled || !reset_count[RB];
    reg pending=0,latched_a0=0;
    reg [7:0] latched_data=0;
    wire chip_write=pending && cen && !chip_reset;
    wire [7:0] status;
    /* verilator lint_off UNUSEDSIGNAL */
    wire irq_n;
    /* verilator lint_on UNUSEDSIGNAL */
    wire sample;
    wire signed [15:0] snd;
    generate if(COMPACT!=0)begin:compact
        jtopl2 #(.COMPACT(COMPACT)) chip(.clk(clk),.rst(chip_reset),.cen(cen),.din(latched_data),.addr(latched_a0),
            .cs_n(!chip_write),.wr_n(!chip_write),.dout(status),.irq_n(irq_n),.snd(snd),.sample(sample));
    end else begin:plain
        jtopl2 chip(.clk(clk),.rst(chip_reset),.cen(cen),.din(latched_data),.addr(latched_a0),
            .cs_n(!chip_write),.wr_n(!chip_write),.dout(status),.irq_n(irq_n),.snd(snd),.sample(sample));
    end endgenerate
    always @* begin
        io_rdata=8'hff;
        if(io_selected && !a0)io_rdata=status;
    end
    reg sample_old=0;
    always @(posedge clk)begin
        phase<=cen ? PW'(next_phase-CEN_MODULUS) : next_phase[PW-1:0];
        if(!reset_n || !enabled)reset_count<=0;
        else if(cen && !reset_count[RB])reset_count<=reset_count+1'b1;
        if(chip_reset)pending<=0;
        else if(io_selected && io_write && !io_read)begin
            pending<=1;latched_a0<=a0;latched_data<=io_wdata;
        end else if(chip_write)pending<=0;
        sample_old<=sample;
        pcm_valid<=!chip_reset && sample && !sample_old;
        if(chip_reset)pcm<=0;
        else if(sample && !sample_old)pcm<=snd;
    end
endmodule
