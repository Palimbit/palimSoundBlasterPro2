// SPDX-License-Identifier: GPL-3.0-or-later
// Unity digital sum, deliberately separate from the unmeasured analog filters.
// Every source is signed 16 bit in the same synchronous sample domain.
module sb_card_audio(
    input wire clk,reset_n,enabled,sample_enable,
    input wire signed [15:0] dsp,opl,cms0_left,cms0_right,cms1_left,cms1_right,aux,
    output reg signed [15:0] left,right,
    output reg valid,clipped
);
    wire signed [18:0] sum_l={{3{dsp[15]}},dsp}+{{3{opl[15]}},opl}+
        {{3{cms0_left[15]}},cms0_left}+{{3{cms1_left[15]}},cms1_left}+{{3{aux[15]}},aux};
    wire signed [18:0] sum_r={{3{dsp[15]}},dsp}+{{3{opl[15]}},opl}+
        {{3{cms0_right[15]}},cms0_right}+{{3{cms1_right[15]}},cms1_right}+{{3{aux[15]}},aux};
    function automatic signed [15:0] saturate(input signed [18:0] value);
        if(value>19'sd32767)saturate=16'sh7fff;
        else if(value< -19'sd32768)saturate=16'sh8000;
        else saturate=value[15:0];
    endfunction
    always @(posedge clk)begin
        valid<=0;
        if(!reset_n || !enabled)begin left<=0;right<=0;clipped<=0;end
        else if(sample_enable)begin
            left<=saturate(sum_l);right<=saturate(sum_r);valid<=1;
            clipped<=sum_l>32767 || sum_l< -32768 || sum_r>32767 || sum_r< -32768;
        end
    end
endmodule
