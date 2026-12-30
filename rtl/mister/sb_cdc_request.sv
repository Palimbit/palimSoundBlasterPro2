// SPDX-License-Identifier: GPL-3.0-or-later
// One bundled request/response in flight. Both domains share reset assertion;
// each releases reset synchronously. Payload stays stable across two FF stages.
module sb_cdc_request #(parameter integer REQUEST_BITS=27,RESPONSE_BITS=9)(
    input wire src_clk,src_reset_n,dst_clk,dst_reset_n,
    input wire src_valid,
    output wire src_ready,
    input wire [REQUEST_BITS-1:0] src_data,
    output reg src_response_valid,
    output reg [RESPONSE_BITS-1:0] src_response,
    output wire dst_valid,
    input wire dst_ready,
    output reg [REQUEST_BITS-1:0] dst_data,
    input wire [RESPONSE_BITS-1:0] dst_response
);
    reg request_toggle=0,ack_toggle=0,source_busy=0,destination_busy=0;
    reg [REQUEST_BITS-1:0] held_request;
    reg [RESPONSE_BITS-1:0] held_response;
    (* ASYNC_REG="TRUE", altera_attribute="-name SYNCHRONIZER_IDENTIFICATION FORCED_IF_ASYNCHRONOUS" *)
    reg [1:0] request_sync=0,ack_sync=0;
    assign src_ready=src_reset_n && !source_busy;
    assign dst_valid=dst_reset_n && destination_busy;
    always @(posedge src_clk or negedge src_reset_n)begin
        if(!src_reset_n)begin
            request_toggle<=0;source_busy<=0;held_request<=0;ack_sync<=0;
            src_response_valid<=0;src_response<=0;
        end else begin
            ack_sync<={ack_sync[0],ack_toggle};src_response_valid<=0;
            if(src_valid && src_ready)begin
                held_request<=src_data;request_toggle<=!request_toggle;source_busy<=1;
            end
            if(source_busy && ack_sync[1]==request_toggle)begin
                src_response<=held_response;src_response_valid<=1;source_busy<=0;
            end
        end
    end
    always @(posedge dst_clk or negedge dst_reset_n)begin
        if(!dst_reset_n)begin
            request_sync<=0;ack_toggle<=0;destination_busy<=0;dst_data<=0;held_response<=0;
        end else begin
            request_sync<={request_sync[0],request_toggle};
            if(!destination_busy && request_sync[1]!=ack_toggle)begin
                dst_data<=held_request;destination_busy<=1;
            end
            if(dst_valid && dst_ready)begin
                held_response<=dst_response;ack_toggle<=request_sync[1];destination_busy<=0;
            end
        end
    end
endmodule
