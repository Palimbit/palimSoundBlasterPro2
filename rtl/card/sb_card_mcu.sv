// SPDX-License-Identifier: GPL-3.0-or-later
// Standalone alternative using unmodified JT8051, pinned by prepare_mcu.py.
// Program ROM stays external; no firmware is contained in this source.
// PRO2=1 wires the ports as DSP 3.02 uses them (docs/pro2/dsp-302-pins.md):
// P1 reads adc_sample while P2.4 is low, P2.5 has no comparator, and
// P2.2/P2.3 are outputs. PRO2=0 is the Sound Blaster 2.0 wiring, unchanged.
module sb_card_mcu #(parameter integer CLOCK_HZ=50000000, parameter bit PRO2=0)(
    input wire clk,reset_n,enabled,
    input wire [15:0] io_base,io_addr,
    input wire io_read,io_write,
    input wire [7:0] io_wdata,
    output wire io_selected,
    output wire [7:0] io_rdata,
    output wire dma_req,
    input wire dma_ack,
    input wire [7:0] dma_data,
    input wire dma_from_device,
    output wire [7:0] dma_rdata,
    output wire irq,
    output wire signed [15:0] pcm,
    output wire pcm_valid,mailbox_overrun,
    input wire [7:0] adc_sample,
    input wire midi_rx,
    output wire midi_tx,
    output wire [15:0] rom_addr,
    input wire [7:0] rom_data,
    output wire [7:0] dac_raw,
    output wire oscillator_enable,
    output wire dac_mute,
    output wire adc_read_n,record_stereo,aux_p22,
    // For the Pro 2 stereo switch: the per-sample DMA request pulse (T1) and
    // the moment the MCU takes a byte from the PC or the DMA.
    output wire sample_request,byte_taken
);
    wire bridge_reset,cold_clearing;
    wire rst=bridge_reset || cold_clearing;
    reg [31:0] phase;
    wire cen=!rst && phase>=CLOCK_HZ-12000000;
    assign oscillator_enable=cen;
    always @(posedge clk)begin
        if(rst)phase<=0;
        else if(cen)phase<=phase+32'd12000000-CLOCK_HZ;
        else phase<=phase+32'd12000000;
    end
    // cen pulses must have an idle system edge between them, per JT8051.
    initial if(CLOCK_HZ<24000000 || CLOCK_HZ>500000000)
        $error("sb_mcu requires a 24..500 MHz system clock");
    wire [7:0] p0,p1,p2,p3,p2in,xdata,ram_data,ram_out;
    wire [15:0] xaddr;
    wire [6:0] ram_addr;
    wire ram_we,x_wr,x_acc;
    wire [7:0] ram_q;
    reg [7:0] xread_q;
    // A machine reset clears IRAM; the DSP's port reset preserves warm state.
    sb_mcu_iram memory(.clk(clk),.cold_reset_n(reset_n),.enable(cen),
        .address(ram_addr),.write_enable(ram_we),.data(ram_out),.q(ram_q),
        .clearing(cold_clearing));
    always @(posedge clk)if(cen)begin
        // MOVX returns a registered byte, retained while the core completes
        // the instruction. The host may refill its mailbox in the meantime.
        if(x_acc && !x_wr)xread_q<=ram_data;
    end
    assign midi_tx=p3[1];
    assign dac_raw=p1;
    assign dac_mute=p2[0];
    // Ideal static comparator. SAR, timing and mute are performed by firmware.
    wire mic_less_than_dac=PRO2 || adc_sample<p1;
    assign adc_read_n=!PRO2 || p2[4];
    assign record_stereo=PRO2 && p2[3];
    assign aux_p22=PRO2 && p2[2];
    assign sample_request=p3[5];
    assign byte_taken=cen && x_acc && !x_wr;
    // The core returns latch AND pins for a port read, as a quasi-bidirectional
    // port does; the firmware writes FFh to P1 before it reads a sample.
    wire [7:0] p1_pins=(PRO2 && !p2[4])?adc_sample:8'hff;
    sb_card_bridge bridge(
        .clk(clk),.reset_n(reset_n),.enabled(enabled),.io_base(io_base),.io_addr(io_addr),
        .io_read(io_read),.io_write(io_write),.io_wdata(io_wdata),
        .io_selected(io_selected),.io_rdata(io_rdata),.mcu_reset(bridge_reset),
        .p1_out(p1),.p2_out(p2),.p3_out(p3),.p2_in(p2in),
        .mic_less_than_dac(mic_less_than_dac),
        .movx_read(cen && x_acc && !x_wr),.movx_write(cen && x_acc && x_wr),
        .movx_wdata(xdata),.movx_rdata(ram_data),.dma_req(dma_req),
        .dma_ack(dma_ack),.dma_data(dma_data),
        .dma_from_device(dma_from_device),.dma_rdata(dma_rdata),.irq(irq),.pcm(pcm),
        .pcm_valid(pcm_valid),.mailbox_overrun(mailbox_overrun));
    jt8051 cpu(
        .rst(rst),.clk(clk),.cen(cen),.int0n(p3[2]),.int1n(p3[3]),
        .p0_i(8'hff),.p1_i(p1_pins),.p2_i(p2in),.p3_i({p3[7:2],1'b1,midi_rx}),
        .p0_o(p0),.p1_o(p1),.p2_o(p2),.p3_o(p3),
        .rom_addr(rom_addr),.rom_data(rom_data),
        .ram_din(ram_q),.ram_dout(ram_out),.ram_addr(ram_addr),.ram_we(ram_we),
        .x_din(xread_q),.x_dout(xdata),.x_addr(xaddr),.x_wr(x_wr),.x_acc(x_acc));
endmodule
