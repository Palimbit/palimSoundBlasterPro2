// SPDX-License-Identifier: GPL-3.0-or-later
// MiSTer F1/F2 BIN downloads. HPS owns SD/filesystem; this receives byte strobes.
// Every command is acknowledged across the CDC mailbox before releasing reset.
module sb_mister_ioctl(
    input wire clk,reset_n,
    input wire ioctl_download,ioctl_wr,
    input wire [15:0] ioctl_index,
    input wire [26:0] ioctl_addr,
    input wire [7:0] ioctl_dout,
    output wire ioctl_wait,
    output reg machine_hold=0,fault=0,
    output wire command_valid,
    input wire command_ready,
    output wire [23:0] command_data,
    input wire response_valid,
    input wire [1:0] response_data
);
    localparam IDLE=0,SETTLE=1,START=2,START_ACK=3,STREAM=4,FINISH_ACK=5,DRAIN=6,ABORT=7,ABORT_ACK=8;
    reg [3:0] state=IDLE;
    reg bank=0;
    reg [3:0] settle=0;
    wire selected=ioctl_index[5:0]==1 || ioctl_index[5:0]==2;
    wire same_file=selected && (ioctl_index[5:0]==2)==bank;
    wire bad_address=|ioctl_addr[26:13];
    assign ioctl_wait=ioctl_download && selected &&
        !(state==DRAIN || (state==STREAM && command_ready));
    assign command_valid=reset_n && (state==START || state==ABORT ||
        (state==STREAM && ((!ioctl_download) || (ioctl_wr && same_file && !bad_address))));
    wire [1:0] opcode=state==START?2'd0:state==ABORT?2'd3:!ioctl_download?2'd2:2'd1;
    assign command_data={opcode,bank,ioctl_addr[12:0],ioctl_dout};
    always @(posedge clk or negedge reset_n)begin
        if(!reset_n)begin state<=IDLE;bank<=0;settle<=0;machine_hold<=0;fault<=0;end
        else case(state)
            IDLE:if(ioctl_download && selected)begin
                bank<=ioctl_index[5:0]==2;machine_hold<=1;fault<=0;settle<=0;state<=SETTLE;
            end
            SETTLE:if(settle==15)state<=START;else settle<=settle+1'b1;
            START:if(command_ready)state<=START_ACK;
            START_ACK:if(response_valid)begin
                if(response_data[1])begin fault<=1;state<=DRAIN;end else state<=STREAM;
            end
            STREAM:begin
                if((ioctl_download && !same_file) || (ioctl_wr && bad_address))begin fault<=1;state<=DRAIN;end
                else if(command_valid && command_ready && !ioctl_download)state<=FINISH_ACK;
                else if(response_valid && response_data[1])begin fault<=1;state<=DRAIN;end
            end
            FINISH_ACK:if(response_valid)begin
                fault<=response_data[1] || !response_data[0];machine_hold<=0;state<=IDLE;
            end
            DRAIN:if(!ioctl_download)state<=ABORT;
            ABORT:if(command_ready)state<=ABORT_ACK;
            ABORT_ACK:if(response_valid)begin machine_hold<=0;fault<=1;state<=IDLE;end
            default:state<=IDLE;
        endcase
    end
endmodule
