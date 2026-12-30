// SPDX-License-Identifier: GPL-3.0-or-later
// Optional ideal linear DAC path, not installed in the card compositions.
// Nominal +5V reference, R38=2.70k, R18=1.50k. DAC0808 sinks current,
// so the I/V output rises with code. U11's DSP mixer branch inverts it.
// Outputs signed Q20 volts before coupling/volume/power amplification.
module sb_dac_linear #(parameter integer SAMPLE_HZ=192000)(
    input wire clk,reset_n,enabled,sample_enable,
    input wire [7:0] dac_code,
    output wire signed [23:0] filtered_volts,mixed_volts,
    output wire filtered_valid,valid,filter_clipped,mixer_clipped
);
    initial if(SAMPLE_HZ!=192000 && SAMPLE_HZ!=384000)$error("supported sample rates: 192000 or 384000");
    // Generated numerically from tools/dac_linear_model.py; independently checked.
    localparam integer L0=SAMPLE_HZ==192000?884588:228748;
    localparam integer L1=SAMPLE_HZ==192000?1769176:457496;
    localparam integer LA1=SAMPLE_HZ==192000?-500105340:-518979584;
    localparam integer LA2=SAMPLE_HZ==192000?236013775:251667427;
    localparam integer M0=SAMPLE_HZ==192000?-20541434:-11453979;
    localparam integer MA1=SAMPLE_HZ==192000?-157511714:-206583968;
    wire [31:0] iv_scaled={24'd0,dac_code}*32'd11378;
    wire signed [23:0] iv_volts=$signed(iv_scaled[23:0]);
    sb_linear_biquad #(.B0(L0),.B1(L1),.B2(L0),.A1(LA1),.A2(LA2)) filter(
        .clk(clk),.reset_n(reset_n),.enabled(enabled),.sample_enable(sample_enable),
        .sample(iv_volts),.result(filtered_volts),.valid(filtered_valid),.clipped(filter_clipped));
    // Filter's registered valid advances the next stage one system edge later.
    sb_linear_biquad #(.B0(M0),.B1(M0),.A1(MA1)) mixer(
        .clk(clk),.reset_n(reset_n),.enabled(enabled),.sample_enable(filtered_valid),
        .sample(filtered_volts),.result(mixed_volts),.valid(valid),.clipped(mixer_clipped));
endmodule
