// SPDX-License-Identifier: GPL-3.0-or-later
// CD input of the Sound Blaster Pro 2 output mix (sb_pro2_audio): the CD
// samples scaled by the CD level of mixer register 28h, then by the master
// level, each channel on its own side, and saturated with the other sources.
// Expected values come from the level table of docs/pro2/card.md; not a
// comparison with a real card.
`timescale 1ns/1ps
module sb_pro2_audio_cd_tb;
    localparam integer CLOCK_HZ=1_000_000;
    reg clk=0;always #500 clk=~clk;
    reg reset_n=0,enabled=1,voice_mute=1;
    reg [7:0] voice_left=8'h80,voice_right=8'h80;
    reg signed [15:0] fm_left=0,fm_right=0,cd_left=0,cd_right=0;
    reg [5:0] voice_volume=6'o44,fm_volume=6'o22,cd_volume=6'o00,master_volume=6'o77;
    wire valid,clipped;
    wire signed [15:0] audio_left,audio_right;
    integer checks=0;
    sb_pro2_audio #(.CLOCK_HZ(CLOCK_HZ)) dut(.*);
    // Q15 gains of levels 0-7: -46, -24, -20, -16, -12, -8, -4, 0 dB.
    function automatic longint g(input integer level);
        case(level)
            0:g=164;1:g=2067;2:g=3277;3:g=5193;4:g=8231;5:g=13045;6:g=20675;default:g=32768;
        endcase
    endfunction
    function automatic longint q(input longint x,input integer level);
        q=(x*g(level))>>>15;
    endfunction
    function automatic longint sat(input longint x);
        sat=x>32767 ? 32767 : x< -32768 ? -32768 : x;
    endfunction
    task automatic check(input bit ok,input string msg);
        if(!ok)$fatal(1,"CHECK %s",msg);
        checks++;
    endtask
    // The second output sample after a change: the first may hold the old one.
    task automatic settle();
        repeat(2)begin do @(posedge clk);while(!valid);end
        #1;
    endtask
    task automatic expect_out(input longint l,input longint r,input string msg);
        settle();
        check(audio_left==l && audio_right==r,
              $sformatf("%s: got %0d %0d, want %0d %0d",msg,audio_left,audio_right,l,r));
    endtask
    initial begin
        repeat(4)@(posedge clk);reset_n=1;
        cd_left=16000;cd_right=-8000;
        expect_out(q(16000,0),q(-8000,0),"CD 0/0 (reset level)");
        cd_volume=6'o77;
        expect_out(16000,-8000,"CD 7/7");
        cd_volume=6'o74;master_volume=6'o47;
        expect_out(q(q(16000,7),4),q(q(-8000,4),7),"CD 7/4 master 4/7");
        cd_volume=6'o77;master_volume=6'o77;cd_right=0;
        expect_out(16000,0,"CD left only");
        cd_left=0;cd_right=12345;
        expect_out(0,12345,"CD right only");
        cd_left=30000;cd_right=-30000;fm_left=30000;fm_right=-30000;fm_volume=6'o77;
        expect_out(sat(60000),sat(-60000),"CD and FM saturate");
        check(clipped,"clipped flag");
        fm_left=0;fm_right=0;cd_volume=6'o33;master_volume=6'o55;cd_left=-20000;cd_right=20000;
        expect_out(q(q(-20000,3),5),q(q(20000,3),5),"CD 3/3 master 5/5");
        $display("PASS PRO2 AUDIO CD checks=%0d",checks);
        $finish;
    end
    initial begin #50_000_000;$fatal(1,"CHECK timeout");end
endmodule
