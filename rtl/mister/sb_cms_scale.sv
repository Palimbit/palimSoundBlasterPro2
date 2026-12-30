// SPDX-License-Identifier: GPL-3.0-or-later
// Exact nominal Q28 current scale used by the native audio reference:
// -round((chip0_code + chip1_code)*2^28/255), with no divider/multiplier.
module sb_cms_scale(input wire [8:0] codes,output wire signed [31:0] volts);
    wire upper=codes>=9'd255;
    wire [8:0] remainder=upper?codes-9'd255:codes;
    wire [31:0] value={23'd0,remainder};
    wire [31:0] fraction=((value+32'd8)>>4);
    wire [31:0] magnitude=(upper?32'd268435456:32'd0)+(value<<20)+(value<<12)+(value<<4)+fraction;
    assign volts=-$signed(magnitude);
endmodule
