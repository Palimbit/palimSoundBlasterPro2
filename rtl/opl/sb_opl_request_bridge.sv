// SPDX-License-Identifier: GPL-3.0-or-later
// One outstanding request. Aborted accepted cycles are drained before reuse.
// Backend shares reset and returns exactly one response per accepted request.
module sb_opl_request_bridge(
    input wire clk,reset_n,enabled,start,write,a0,cancel,
    input wire [7:0] data,
    output wire available,done,
    output reg [7:0] result,
    output reg error,
    output wire req_valid,
    output reg req_write,
    output wire [19:0] req_addr,
    output reg [7:0] req_data,
    input wire req_ready,rsp_valid,rsp_error,
    input wire [7:0] rsp_data
);
    localparam [2:0] IDLE=0,ISSUE=1,WAIT_REPLY=2,COMPLETE=3,DRAIN=4;
    reg [2:0] state;
    reg address_bit;
    assign available=state==IDLE || state==COMPLETE;
    assign done=reset_n && enabled && state==COMPLETE && !start;
    assign req_valid=reset_n && enabled && state==ISSUE && !cancel;
    assign req_addr={19'h001c4,address_bit};
    always @(posedge clk)begin
        if(!reset_n || !enabled)begin
            state<=IDLE;result<=8'hff;error<=0;req_write<=0;req_data<=0;address_bit<=0;
        end else begin
            if(start && available)begin
                state<=ISSUE;req_write<=write;req_data<=data;address_bit<=a0;
                result<=8'hff;error<=0;
            end else case(state)
                ISSUE:begin
                    if(cancel)state<=IDLE;
                    else if(req_ready)begin
                        if(rsp_valid)begin result<=rsp_error?8'hff:rsp_data;error<=rsp_error;state<=COMPLETE;end
                        else state<=WAIT_REPLY;
                    end
                end
                WAIT_REPLY:begin
                    if(rsp_valid)begin
                        if(cancel)state<=IDLE;
                        else begin result<=rsp_error?8'hff:rsp_data;error<=rsp_error;state<=COMPLETE;end
                    end else if(cancel)state<=DRAIN;
                end
                DRAIN:if(rsp_valid)state<=IDLE;
                default:begin end
            endcase
        end
    end
endmodule
