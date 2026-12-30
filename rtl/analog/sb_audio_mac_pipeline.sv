// SPDX-License-Identifier: GPL-3.0-or-later
// One term per clock. Keep full products and accumulator precision; round only
// at a row boundary, exactly as the original matrix evaluation. Four registered
// stages separate operand selection, multiply, accumulation and rounded limit.
module sb_audio_mac_pipeline #(
    parameter integer WIDTH=32,FRACTION=30,ACC_BITS=2*WIDTH+4,TAG_BITS=2,LANES=1
)(
    input wire clk,reset_n,enabled,issue,first,last,
    input wire [TAG_BITS-1:0] tag,
    input wire signed [WIDTH-1:0] operand,coefficient,
    input wire signed [WIDTH-1:0] operand_extra,coefficient_extra,
    output reg valid,overflow,
    output reg [TAG_BITS-1:0] result_tag,
    output reg signed [WIDTH-1:0] result
);
    reg v0,v1,v2,f0,f1,l0,l1;
    reg [TAG_BITS-1:0] t0,t1,t2;
    reg signed [WIDTH-1:0] a0,b0;
    reg signed [2*WIDTH-1:0] product;
    wire signed [2*WIDTH-1:0] product_extra;
    generate if(LANES==2)begin:second
        reg signed [WIDTH-1:0] a,b;
        reg signed [2*WIDTH-1:0] p;
        always @(posedge clk)begin
            if(!reset_n || !enabled)begin a<=0;b<=0;p<=0;end
            else begin
                if(issue)begin a<=operand_extra;b<=coefficient_extra;end
                if(v0)p<=a*b;
            end
        end
        assign product_extra=p;
    end else begin:single
        assign product_extra=0;
    end endgenerate
    reg signed [ACC_BITS-1:0] accumulator;
    wire signed [ACC_BITS-1:0] term={{(ACC_BITS-2*WIDTH){product[2*WIDTH-1]}},product}
        +{{(ACC_BITS-2*WIDTH){product_extra[2*WIDTH-1]}},product_extra};
    localparam signed [ACC_BITS-1:0] HALF=ACC_BITS'(1)<<(FRACTION-1);
    localparam signed [ACC_BITS-1:0] MAXIMUM=(ACC_BITS'(1)<<(WIDTH-1))-1;
    localparam signed [ACC_BITS-1:0] MINIMUM=-(ACC_BITS'(1)<<(WIDTH-1));
    // Arithmetic shift rounds down. Subtracting one for a negative value
    // preserves the original nearest rounding with halfway cases away from 0.
    // The supported matrix rows have at most five full-width products, leaving
    // accumulator headroom for this addition without changing its precision.
    wire signed [ACC_BITS-1:0] adjusted=accumulator+HALF-ACC_BITS'(accumulator<0);
    wire signed [ACC_BITS-1:0] rounded=adjusted>>>FRACTION;
    always @(posedge clk)begin
        valid<=0;
        if(!reset_n || !enabled)begin
            v0<=0;v1<=0;v2<=0;f0<=0;f1<=0;l0<=0;l1<=0;
            t0<=0;t1<=0;t2<=0;a0<=0;b0<=0;product<=0;
            accumulator<=0;overflow<=0;result<=0;result_tag<=0;
        end else begin
            v0<=issue;v1<=v0;v2<=v1 && l1;valid<=v2;
            if(issue)begin a0<=operand;b0<=coefficient;f0<=first;l0<=last;t0<=tag;end
            if(v0)begin product<=a0*b0;f1<=f0;l1<=l0;t1<=t0;end
            if(v1)begin accumulator<=f1?term:accumulator+term;t2<=t1;end
            if(v2)begin
                overflow<=rounded>MAXIMUM || rounded<MINIMUM;result_tag<=t2;
                result<=rounded>MAXIMUM?{1'b0,{(WIDTH-1){1'b1}}}:
                        rounded<MINIMUM?{1'b1,{(WIDTH-1){1'b0}}}:rounded[WIDTH-1:0];
            end
        end
    end
endmodule
