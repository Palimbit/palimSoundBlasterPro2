// SPDX-License-Identifier: GPL-3.0-or-later
`timescale 1ns/1ps
module sb_audio_mac_check #(parameter W=32,F=30,L=1)(output reg done=0);
    reg clk=0;always #10 clk=~clk;
    reg reset_n=0,enabled=1,issue=0,first=0,last=0;
    reg [1:0] tag=0;
    reg signed [W-1:0] operand=0,coefficient=0,operand_extra=0,coefficient_extra=0;
    wire valid,overflow;wire [1:0] result_tag;wire signed [W-1:0] result;
    sb_audio_mac_pipeline #(.WIDTH(W),.FRACTION(F),.LANES(L)) dut(.*);
    reg signed [127:0] sum,rounded,expected[0:4095];
    reg expected_clip[0:4095];reg [1:0] expected_tag[0:4095];
    integer head=0,tail=0,checked=0;
    reg [63:0] noise=64'h0123456789abcdef;
    localparam signed [127:0] HIGH=(128'sd1<<(W-1))-1,LOW=-(128'sd1<<(W-1));
    task randomize;
        begin noise=noise^(noise<<13);noise=noise^(noise>>7);noise=noise^(noise<<17);end
    endtask
    always @(posedge clk)begin
        #1;
        if(valid)begin
            if(head>=tail || $signed(result)!=$signed(expected[head]) || overflow!==expected_clip[head] || result_tag!==expected_tag[head])
                $fatal(1,"MAC oracle differs W=%0d L=%0d row=%0d got=%0d expected=%0d",W,L,head,result,expected[head]);
            head++;checked++;
        end
    end
    initial begin
        repeat(4)@(negedge clk);reset_n=1;
        for(integer row=0;row<2000;row++)begin
            sum=0;
            for(integer term=0;term<1+row%5;term++)begin
                @(negedge clk);
                randomize();operand=W'(noise);randomize();coefficient=W'(noise);
                randomize();operand_extra=W'(noise);randomize();coefficient_extra=W'(noise);
                // Halfway ties, zero, extrema and both saturation directions.
                if(row<16)begin
                    operand=row[0]?-1:1;coefficient=W'(128'sd1<<(F-1));
                    operand_extra=0;coefficient_extra=0;
                end
                if(row>=16 && row<32)begin
                    operand=row[0]?W'(LOW):W'(HIGH);coefficient=W'(HIGH);
                    operand_extra=operand;coefficient_extra=coefficient;
                end
                issue=1;first=term==0;last=term==row%5;tag=2'(row);
                sum=sum+$signed(operand)*$signed(coefficient);
                if(L==2)sum=sum+$signed(operand_extra)*$signed(coefficient_extra);
                if(last)begin
                    rounded=sum>=0?(sum+(128'sd1<<(F-1)))>>>F:-(((-sum)+(128'sd1<<(F-1)))>>>F);
                    expected[tail]=rounded>HIGH?HIGH:rounded<LOW?LOW:rounded;
                    expected_clip[tail]=rounded>HIGH || rounded<LOW;expected_tag[tail]=tag;tail++;
                end
            end
            if(row%7==0)begin @(negedge clk);issue=0;end
        end
        @(negedge clk);issue=0;repeat(8)@(negedge clk);
        if(head!=tail || checked!=2000)$fatal(1,"MAC coverage");
        // Reset and disable must discard even a completed row in flight.
        for(integer mode=0;mode<2;mode++)begin
            issue=1;first=1;last=1;
            @(negedge clk);issue=0;
            if(mode==0)reset_n=0;else enabled=0;
            repeat(5)@(negedge clk);reset_n=1;enabled=1;
            repeat(6)@(negedge clk);
            if(valid || checked!=2000)$fatal(1,"MAC reset flush");
        end
        $display("PASS MAC width=%0d lanes=%0d rows=%0d",W,L,checked);done=1;
    end
endmodule
module sb_audio_mac_tb;
    wire a,b,c;
    sb_audio_mac_check #(.W(32),.F(30),.L(1)) x(a);
    sb_audio_mac_check #(.W(32),.F(30),.L(2)) y(b);
    sb_audio_mac_check #(.W(40),.F(36),.L(1)) z(c);
    initial begin wait(a&&b&&c);$display("PASS AUDIO MAC rows=6000 reset_flush=6");$finish;end
    initial begin #1000000;$fatal(1,"timeout");end
endmodule
