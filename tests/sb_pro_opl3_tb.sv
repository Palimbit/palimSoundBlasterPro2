// SPDX-License-Identifier: GPL-3.0-or-later
// Port adapter of the Sound Blaster Pro 2 FM over the prepared OPL3 channels:
// port map, status and timer detection, register banks and stereo routing.
// Checks activity and routing only; it does not compare the synthesis with a
// YMF262 or with another implementation.
`timescale 1ns/1ps
module sb_pro_opl3_tb;
    parameter integer CLOCK_HZ=50000000;
    localparam realtime HALF_NS=500000000.0/CLOCK_HZ;
    reg clk=0;always #(HALF_NS)clk=~clk;
    reg reset_n=0,enabled=1;
    reg [15:0] io_base=16'h220,io_addr=0;
    reg io_read=0,io_write=0;
    reg [7:0] io_wdata=0;
    wire io_selected,pcm_valid;
    wire [7:0] io_rdata;
    wire signed [15:0] pcm_left,pcm_right;
    integer checks=0,samples=0,peak_left=0,peak_right=0;
    sb_pro_opl3 #(.CLOCK_HZ(CLOCK_HZ)) dut(.*);
    function automatic integer magnitude(input signed [15:0] v);
        magnitude=v<0?-v:v;
    endfunction
    always @(posedge clk)if(pcm_valid)begin
        samples<=samples+1;
        if(magnitude(pcm_left)>peak_left)peak_left<=magnitude(pcm_left);
        if(magnitude(pcm_right)>peak_right)peak_right<=magnitude(pcm_right);
    end
    task automatic check(input bit ok,input string msg);
        if(!ok)$fatal(1,"CHECK %s (left peak %0d, right peak %0d, samples %0d)",msg,peak_left,peak_right,samples);
        checks++;
    endtask
    task automatic step(input integer n);repeat(n)begin @(posedge clk);#1;end endtask
    task automatic microseconds(input integer n);step(n*(CLOCK_HZ/1000000));endtask
    task automatic out(input [15:0] port,input byte value);
        @(negedge clk);io_addr=port;io_wdata=value;io_write=1;step(1);@(negedge clk);io_write=0;
    endtask
    task automatic in(input [15:0] port,output byte value);
        @(negedge clk);io_addr=port;io_read=1;#1;value=io_rdata;step(1);@(negedge clk);io_read=0;
    endtask
    // Register write through 388h/389h (bank 0) or 38Ah/38Bh (bank 1).
    task automatic fm(input bit bank_one,input byte index,input byte value);
        out(bank_one?16'h38a:16'h388,index);out(bank_one?16'h38b:16'h389,value);
    endtask
    // Skip the samples already in flight when the registers changed.
    task automatic listen(input integer us);
        microseconds(200);@(negedge clk);peak_left=0;peak_right=0;samples=0;microseconds(us);
    endtask
    task automatic tone(input byte routing);
        fm(0,8'hb0,8'h00);                      // key off
        fm(0,8'h20,8'h21);fm(0,8'h23,8'h21);    // sustained, multiple 1
        fm(0,8'h40,8'h3f);fm(0,8'h43,8'h00);    // modulator silent, carrier full
        fm(0,8'h60,8'hf0);fm(0,8'h63,8'hf0);    // fastest attack
        fm(0,8'h80,8'h0f);fm(0,8'h83,8'h0f);
        fm(0,8'hc0,routing);
        fm(0,8'ha0,8'h98);fm(0,8'hb0,8'h31);    // key on
    endtask
    initial begin : suite
        byte value;
        step(8);reset_n=1;step(600);            // both register banks cleared
        // Port map.
        @(negedge clk);
        io_addr=16'h388;#1;check(io_selected,"388h");io_addr=16'h38b;#1;check(io_selected,"38Bh");
        io_addr=16'h38c;#1;check(!io_selected,"38Ch is not FM");io_addr=16'h387;#1;check(!io_selected,"387h is not FM");
        io_addr=16'h220;#1;check(io_selected,"base+0");io_addr=16'h223;#1;check(io_selected,"base+3");
        io_addr=16'h224;#1;check(!io_selected,"base+4 is the mixer");io_addr=16'h226;#1;check(!io_selected,"base+6 is the DSP");
        io_addr=16'h228;#1;check(io_selected,"base+8");io_addr=16'h229;#1;check(io_selected,"base+9");
        io_addr=16'h22a;#1;check(!io_selected,"base+A is the DSP");
        // Status: 00h at rest, which tells this chip from a YM3812 (06h).
        in(16'h388,value);check(value==8'h00,"status at rest is 00h");
        in(16'h389,value);check(value==8'hff,"address 1 reads FFh");
        in(16'h38a,value);check(value==8'hff,"address 2 reads FFh");
        in(16'h38b,value);check(value==8'hff,"address 3 reads FFh");
        in(16'h220,value);check(value==8'h00,"status at base+0");
        in(16'h228,value);check(value==8'h00,"status at base+8");
        // The usual AdLib timer detection.
        fm(0,8'h04,8'h60);fm(0,8'h04,8'h80);
        in(16'h388,value);check((value&8'he0)==8'h00,"timer flags clear");
        fm(0,8'h02,8'hff);fm(0,8'h04,8'h21);microseconds(200);
        in(16'h388,value);check((value&8'he0)==8'hc0,"timer 1 expired");
        check(value[4:0]==0,"low status bits stay 0");
        fm(0,8'h04,8'h60);fm(0,8'h04,8'h80);
        in(16'h388,value);check(value==8'h00,"timer flags cleared again");
        // The same registers through base+8/base+9.
        out(16'h228,8'h02);out(16'h229,8'hff);out(16'h228,8'h04);out(16'h229,8'h21);microseconds(200);
        in(16'h228,value);check((value&8'he0)==8'hc0,"timer 1 through base+8/base+9");
        fm(0,8'h04,8'h60);fm(0,8'h04,8'h80);
        // Register 04h of bank 1 is not the timer control.
        fm(0,8'h02,8'hff);fm(1,8'h04,8'h21);microseconds(200);
        in(16'h388,value);check(value==8'h00,"bank 1 register 04h does not start a timer");
        // In bank 1 that register selects four-operator channels: undo it.
        fm(1,8'h04,8'h00);
        // Silence before any note.
        listen(3000);check(samples>100,"samples are produced");
        check(peak_left==0 && peak_right==0,"silent before a note");
        // OPL3 mode: a note routed to one side only.
        fm(1,8'h05,8'h01);
        tone(8'h10);listen(6000);check(peak_left>1000 && peak_right==0,"left only");
        tone(8'h20);listen(6000);check(peak_right>1000 && peak_left==0,"right only");
        tone(8'h30);listen(6000);check(peak_left>1000 && peak_right>1000,"both sides");
        tone(8'h00);listen(6000);check(peak_left==0 && peak_right==0,"routed to neither side");
        // Four-operator pairing takes channel 0 out of the two-operator sum.
        tone(8'h30);fm(1,8'h04,8'h01);listen(6000);check(peak_left<=1 && peak_right<=1,"channel 0 paired: no two-operator output");
        fm(1,8'h04,8'h00);listen(6000);check(peak_left>1000 && peak_right>1000,"pairing removed: output returns");
        // Outside OPL3 mode the routing bits are ignored: both sides sound.
        fm(1,8'h05,8'h00);tone(8'h00);listen(6000);check(peak_left>1000 && peak_right>1000,"compatibility mode ignores routing");
        fm(1,8'h05,8'h01);
        // Sample rate: 3,579,545/72 Hz.
        listen(20000);check(samples>=993 && samples<=996,"49,716 Hz sample rate over 20 ms");
        // Key off and a disabled card are silent; re-enabling starts clean.
        fm(0,8'hb0,8'h00);listen(6000);
        enabled=0;step(4);
        @(negedge clk);io_addr=16'h388;#1;check(!io_selected,"disabled card is not selected");
        check(pcm_left==0 && pcm_right==0,"disabled card is silent");
        enabled=1;step(600);
        in(16'h388,value);check(value==8'h00,"status after re-enable");
        listen(3000);check(peak_left==0 && peak_right==0,"silent after re-enable");
        $display("PASS PRO OPL3 clock=%0d checks=%0d",CLOCK_HZ,checks);
        $finish;
    end
    initial begin #2000000000;$fatal(1,"OPL3 suite timeout");end
endmodule
