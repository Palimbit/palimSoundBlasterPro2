// SPDX-License-Identifier: GPL-3.0-or-later
// PCS86 byte-fabric slave + channel-1 peripheral handshake, outside the card.
// Reserved absent-card addresses return FF through the card, without trapping.
module sb_pcs86_bus(
    input wire clk,reset_n,
    input wire req_valid,req_io,req_write,req_inta,
    input wire [19:0] req_addr,
    input wire [7:0] req_data,
    output wire req_ready,rsp_valid,rsp_error,
    output wire [7:0] rsp_data,
    output wire next_valid,
    input wire next_ready,next_rsp,next_error,
    input wire [7:0] next_data,
    input wire device_valid,device_write,
    input wire [7:0] device_data,
    output wire device_ready,
    output wire [7:0] device_rdata,
    output wire command_valid,
    input wire command_ready,
    output wire [26:0] command_data,
    input wire response_valid,
    input wire [8:0] response_data
);
    localparam IDLE=0,WAIT_REPLY=1,RETIRE=2;
    reg [1:0] state=IDLE;
    reg dma_transaction=0;
    wire reserved_io=req_io && !req_inta && req_addr[19:16]==0 &&
        (req_addr[15:4]==12'h022 || req_addr[15:1]==15'h1c4 || req_addr[15:3]==13'h040);
    wire cpu_issue=req_valid && reserved_io;
    assign command_valid=reset_n && state==IDLE && (cpu_issue || device_valid);
    assign command_data=cpu_issue?{1'b0,1'b0,req_write,req_addr[15:0],req_data}:
        {1'b1,!device_write,1'b0,16'd0,device_data};
    assign req_ready=reset_n && state==IDLE && (reserved_io?command_ready:next_ready);
    assign next_valid=reset_n && state==IDLE && req_valid && !reserved_io;
    wire local_response=state==WAIT_REPLY && response_valid;
    assign rsp_valid=reset_n && ((local_response && !dma_transaction) || next_rsp);
    assign rsp_error=local_response && !dma_transaction?response_data[8]:next_error;
    assign rsp_data=local_response && !dma_transaction?response_data[7:0]:next_data;
    assign device_ready=reset_n && local_response && dma_transaction;
    assign device_rdata=response_data[7:0];
    always @(posedge clk or negedge reset_n)begin
        if(!reset_n)begin state<=IDLE;dma_transaction<=0;end
        else case(state)
            IDLE:if(command_valid && command_ready)begin state<=WAIT_REPLY;dma_transaction<=!cpu_issue;end
            WAIT_REPLY:if(response_valid)state<=RETIRE;
            RETIRE:state<=IDLE;
            default:state<=IDLE;
        endcase
    end
endmodule
