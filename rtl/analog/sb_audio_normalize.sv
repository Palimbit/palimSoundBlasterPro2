// SPDX-License-Identifier: GPL-3.0-or-later
// Isolated Q28 incremental volts -> signed PCM16. No filtering or DC removal.
// Full scale is 2**FS_POW volts: engineering output reference, not calibration.
module sb_audio_normalize #(parameter integer FS_POW=2)(
    input wire clk,reset_n,enabled,sample_enable,
    input wire signed [31:0] left_volts,right_volts,
    output wire ready,
    output reg valid,clip_left,clip_right,
    output wire clipped,
    output reg signed [15:0] left,right
);
    initial if(FS_POW<0 || FS_POW>3)$error("FS_POW must be 0..3 (1,2,4,8 volts)");
    localparam integer SHIFT=13+FS_POW;
    assign ready=reset_n && enabled;
    assign clipped=clip_left || clip_right;
    function automatic [16:0] convert(input signed [31:0] volts);
        reg signed [33:0] wide,magnitude,rounded,value;
        begin
            wide={{2{volts[31]}},volts};magnitude=wide<0?-wide:wide;
            rounded=(magnitude+(34'sd1 << (SHIFT-1))) >>> SHIFT;
            value=wide<0?-rounded:rounded;
            if(value>34'sd32767)convert={1'b1,16'h7fff};
            else if(value< -34'sd32768)convert={1'b1,16'h8000};
            else convert={1'b0,value[15:0]};
        end
    endfunction
    always @(posedge clk)begin
        valid<=0;
        if(!reset_n || !enabled)begin left<=0;right<=0;clip_left<=0;clip_right<=0;end
        else if(sample_enable)begin
            {clip_left,left}<=convert(left_volts);{clip_right,right}<=convert(right_volts);valid<=1;
        end
    end
endmodule
