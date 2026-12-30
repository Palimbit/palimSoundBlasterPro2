// SPDX-License-Identifier: GPL-3.0-or-later
// Two unmodified Sorgelig SAA1099 engines, pinned in docs/cms-dependency.json.
// CLK14M318/2 represented by a rational enable in the common system domain.
module sb_cms_pair #(parameter integer CLOCK_HZ=50000000,CMS_CLOCK_HZ=7159090)(
    input wire clk,reset_n,enabled,
    input wire [1:0] write_strobe,
    input wire a0,
    input wire [7:0] data,
    output wire signed [15:0] chip0_left,chip0_right,chip1_left,chip1_right,
    output wire clock_enable
);
    reg [31:0] phase;
    wire ce=phase>=CLOCK_HZ-CMS_CLOCK_HZ;
    assign clock_enable=ce && reset_n && enabled;
    always @(posedge clk)begin
        if(!reset_n || !enabled)phase<=0;
        else if(ce)phase<=phase+CMS_CLOCK_HZ-CLOCK_HZ;
        else phase<=phase+CMS_CLOCK_HZ;
    end
    initial if(CLOCK_HZ<CMS_CLOCK_HZ)$error("CMS clock exceeds system clock");
    wire [7:0] left0,right0,left1,right1;
    saa1099 chip0(.clk_sys(clk),.ce(clock_enable),.rst_n(reset_n && enabled),
        .cs_n(1'b0),.a0(a0),.wr_n(!write_strobe[0]),.din(data),.out_l(left0),.out_r(right0));
    saa1099 chip1(.clk_sys(clk),.ce(clock_enable),.rst_n(reset_n && enabled),
        .cs_n(1'b0),.a0(a0),.wr_n(!write_strobe[1]),.din(data),.out_l(left1),.out_r(right1));
    // Preserve zero at chip mute. DC removal and calibrated analog gain remain
    // separate work; do not subtract a fixed midpoint from silent outputs.
    assign chip0_left=enabled && reset_n?$signed({2'b00,left0,6'b0}):16'sd0;
    assign chip0_right=enabled && reset_n?$signed({2'b00,right0,6'b0}):16'sd0;
    assign chip1_left=enabled && reset_n?$signed({2'b00,left1,6'b0}):16'sd0;
    assign chip1_right=enabled && reset_n?$signed({2'b00,right1,6'b0}):16'sd0;
endmodule
