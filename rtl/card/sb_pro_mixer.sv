// SPDX-License-Identifier: GPL-3.0-or-later
// Register file of the Sound Blaster Pro mixer (CT1345) as the PC sees it:
// index port base+4, data port base+5. Behavioural: there is no schematic,
// datasheet or measurement of the chip. What is documented by Creative and
// what is a minimal reading is listed in docs/pro2/ct1345-registers.md. This
// module holds the registers only; it applies no gain and no filter.
//
//  - The index is decoded in full; only the documented indexes hold data.
//  - A write to index 00h resets the mixer.
//  - Only the documented bits are stored; every other bit reads 0.
//  - An index with no register, and the index port, read FFh.
module sb_pro_mixer(
    input wire clk,reset_n,enabled,
    input wire [15:0] io_base,io_addr,
    input wire io_read,io_write,
    input wire [7:0] io_wdata,
    output wire io_selected,
    output reg [7:0] io_rdata,
    // Three-bit levels, 7 loudest. {left,right}.
    output reg [5:0] voice_volume,master_volume,fm_volume,cd_volume,line_volume,
    output reg [1:0] mic_volume,
    output reg [1:0] input_source,      // 0 or 2 microphone, 1 CD, 3 line
    output reg input_filter_high,       // 0: 3.2 kHz, 1: 8.8 kHz
    output reg input_filter_bypass,output_filter_bypass,
    output reg stereo,
    output reg reset_pulse,             // one clock: the PC reset the mixer
    output reg output_write_pulse       // one clock: the PC wrote the output control
);
    wire a_index=io_addr==io_base+16'h4;
    wire a_data=io_addr==io_base+16'h5;
    assign io_selected=enabled && (a_index || a_data);
    wire wr=io_selected && io_write && !io_read;
    reg [7:0] index;
    localparam [7:0] R_RESET=8'h00,R_VOICE=8'h04,R_MIC=8'h0a,R_INPUT=8'h0c,R_OUTPUT=8'h0e,
        R_MASTER=8'h22,R_FM=8'h26,R_CD=8'h28,R_LINE=8'h2e;
    // A level keeps three bits per channel in bits 7:5 and 3:1.
    function automatic [7:0] level(input [5:0] v);
        level={v[5:3],1'b0,v[2:0],1'b0};
    endfunction
    always @* begin
        io_rdata=8'hff;
        if(io_selected && a_data)case(index)
            R_VOICE:io_rdata=level(voice_volume);
            R_MIC:io_rdata={5'b00000,mic_volume,1'b0};
            R_INPUT:io_rdata={2'b00,input_filter_bypass,1'b0,input_filter_high,input_source,1'b0};
            R_OUTPUT:io_rdata={2'b00,output_filter_bypass,3'b000,stereo,1'b0};
            R_MASTER:io_rdata=level(master_volume);
            R_FM:io_rdata=level(fm_volume);
            R_CD:io_rdata=level(cd_volume);
            R_LINE:io_rdata=level(line_volume);
            default:io_rdata=8'hff;
        endcase
    end
    task automatic defaults;
        begin
            voice_volume<=6'o44;master_volume<=6'o44;fm_volume<=6'o44;
            cd_volume<=0;line_volume<=0;mic_volume<=0;input_source<=0;
            input_filter_high<=0;input_filter_bypass<=0;output_filter_bypass<=0;stereo<=0;
        end
    endtask
    always @(posedge clk)begin
        reset_pulse<=0;output_write_pulse<=0;
        if(!reset_n || !enabled)begin index<=0;defaults();end
        else if(wr && a_index)index<=io_wdata;
        else if(wr && a_data)case(index)
            R_RESET:begin defaults();reset_pulse<=1;end
            R_VOICE:voice_volume<={io_wdata[7:5],io_wdata[3:1]};
            R_MIC:mic_volume<=io_wdata[2:1];
            R_INPUT:begin
                input_filter_bypass<=io_wdata[5];input_filter_high<=io_wdata[3];
                input_source<=io_wdata[2:1];
            end
            R_OUTPUT:begin output_filter_bypass<=io_wdata[5];stereo<=io_wdata[1];output_write_pulse<=1;end
            R_MASTER:master_volume<={io_wdata[7:5],io_wdata[3:1]};
            R_FM:fm_volume<={io_wdata[7:5],io_wdata[3:1]};
            R_CD:cd_volume<={io_wdata[7:5],io_wdata[3:1]};
            R_LINE:line_volume<={io_wdata[7:5],io_wdata[3:1]};
            default:;
        endcase
    end
endmodule
