// SPDX-License-Identifier: GPL-3.0-or-later
// Register behaviour of the Sound Blaster Pro mixer model against the values
// listed in docs/pro2/ct1345-registers.md. Not a comparison with a real card.
`timescale 1ns/1ps
module sb_pro_mixer_tb;
    reg clk=0;always #10 clk=~clk;
    reg reset_n=0,enabled=1;
    reg [15:0] io_base=16'h220,io_addr=0;
    reg io_read=0,io_write=0;
    reg [7:0] io_wdata=0;
    wire io_selected,input_filter_high,input_filter_bypass,output_filter_bypass,stereo,reset_pulse,output_write_pulse;
    wire [7:0] io_rdata;
    wire [5:0] voice_volume,master_volume,fm_volume,cd_volume,line_volume;
    wire [1:0] mic_volume,input_source;
    integer checks=0,resets=0;
    sb_pro_mixer dut(.*);
    always @(posedge clk)if(reset_pulse)resets<=resets+1;
    task automatic check(input bit ok,input string msg);
        if(!ok)$fatal(1,"CHECK %s",msg);
        checks++;
    endtask
    task automatic step(input integer n);repeat(n)begin @(posedge clk);#1;end endtask
    task automatic out(input integer off,input byte value);
        @(negedge clk);io_addr=io_base+16'(off);io_wdata=value;io_write=1;
        step(1);@(negedge clk);io_write=0;
    endtask
    task automatic in(input integer off,output byte value);
        @(negedge clk);io_addr=io_base+16'(off);io_read=1;#1;value=io_rdata;
        step(1);@(negedge clk);io_read=0;
    endtask
    task automatic set(input byte index,input byte value);out(4,index);out(5,value);endtask
    task automatic expect_reg(input byte index,input byte expected,input string msg);
        byte value;out(4,index);in(5,value);
        check(value==expected,$sformatf("%s: index %02h read %02h expected %02h",msg,index,value,expected));
    endtask
    // Every stored bit, to show that a write elsewhere changed nothing.
    wire [40:0] state={voice_volume,master_volume,fm_volume,cd_volume,line_volume,mic_volume,
        input_source,input_filter_high,input_filter_bypass,output_filter_bypass,stereo};
    task automatic expect_defaults(input string msg);
        expect_reg(8'h04,8'h88,msg);expect_reg(8'h22,8'h88,msg);expect_reg(8'h26,8'h88,msg);
        expect_reg(8'h28,8'h00,msg);expect_reg(8'h2e,8'h00,msg);expect_reg(8'h0a,8'h00,msg);
        expect_reg(8'h0c,8'h00,msg);expect_reg(8'h0e,8'h00,msg);
        check(voice_volume==6'o44 && master_volume==6'o44 && fm_volume==6'o44,{msg,": levels 4"});
        check(cd_volume==0 && line_volume==0 && mic_volume==0,{msg,": CD, line and microphone 0"});
        check(!stereo && !output_filter_bypass && !input_filter_bypass && !input_filter_high && input_source==0,
            {msg,": mono, filters on, microphone"});
    endtask
    // An index without a register stores nothing, resets nothing and reads FFh.
    task automatic expect_empty(input byte index);
        reg [40:0] kept;integer seen;
        kept=state;seen=resets;
        set(index,8'h00);set(index,8'hff);step(2);
        check(state==kept && resets==seen,$sformatf("%02hh writes nothing",index));
        expect_reg(index,8'hff,$sformatf("%02hh reads FFh",index));
    endtask
    initial begin : suite
        byte value;integer seen;
        byte empty[21]='{8'h01,8'h02,8'h06,8'h08,8'h0f,8'h10,8'h11,8'h1e,8'h1f,8'h20,8'h24,8'h2a,8'h2c,
            8'h30,8'h3e,8'h40,8'h44,8'h80,8'h8e,8'hc0,8'hff};
        step(4);reset_n=1;step(2);
        expect_defaults("power-on");
        // Ports: only base+4 and base+5 belong to the mixer.
        @(negedge clk);io_addr=16'h226;#1;check(!io_selected,"base+6 is not the mixer");
        io_addr=16'h224;#1;check(io_selected,"base+4 selected");
        io_addr=16'h225;#1;check(io_selected,"base+5 selected");
        in(4,value);check(value==8'hff,"index port reads FFh");
        // Levels keep three bits per channel; bits 4 and 0 read as 0.
        set(8'h04,8'h00);expect_reg(8'h04,8'h00,"voice 0");check(voice_volume==0,"voice level 0");
        set(8'h04,8'hff);expect_reg(8'h04,8'hee,"voice 7");check(voice_volume==6'o77,"voice level 7");
        set(8'h04,8'h11);expect_reg(8'h04,8'h00,"voice unused bits");check(voice_volume==0,"bits 4 and 0 store nothing");
        set(8'h04,8'h6a);expect_reg(8'h04,8'h6a,"voice 3/5");check(voice_volume==6'o35,"voice left 3 right 5");
        set(8'h22,8'hd5);expect_reg(8'h22,8'hc4,"master 6/2");check(master_volume==6'o62,"master left 6 right 2");
        set(8'h26,8'h3f);expect_reg(8'h26,8'h2e,"FM 1/7");check(fm_volume==6'o17,"FM left 1 right 7");
        set(8'h28,8'hb9);expect_reg(8'h28,8'ha8,"CD 5/4");check(cd_volume==6'o54,"CD left 5 right 4");
        set(8'h2e,8'h57);expect_reg(8'h2e,8'h46,"line 2/3");check(line_volume==6'o23,"line left 2 right 3");
        check(voice_volume==6'o35 && master_volume==6'o62,"registers are independent");
        // Microphone level: two bits.
        set(8'h0a,8'hff);expect_reg(8'h0a,8'h06,"microphone 3");check(mic_volume==3,"microphone level 3");
        set(8'h0a,8'h02);expect_reg(8'h0a,8'h02,"microphone 1");
        // Input control: source, filter frequency, filter bypass.
        set(8'h0c,8'hff);expect_reg(8'h0c,8'h2e,"input all set");
        check(input_source==3 && input_filter_high && input_filter_bypass,"line, 8.8 kHz, bypass");
        set(8'h0c,8'h02);expect_reg(8'h0c,8'h02,"input CD");check(input_source==1 && !input_filter_high && !input_filter_bypass,"CD, 3.2 kHz, filter on");
        // Output control: only bits 5 and 1 are stored.
        set(8'h0e,8'hff);expect_reg(8'h0e,8'h22,"output all set");check(stereo && output_filter_bypass,"stereo, bypass");
        set(8'h0e,8'h02);expect_reg(8'h0e,8'h02,"stereo only");check(stereo && !output_filter_bypass,"stereo, filter on");
        set(8'h0e,8'h20);expect_reg(8'h0e,8'h20,"bypass only");check(!stereo && output_filter_bypass,"mono, bypass");
        // Full decode: no index answers for another one.
        expect_reg(8'h0f,8'hff,"no mirror 0Fh");expect_reg(8'h1e,8'hff,"no mirror 1Eh");expect_reg(8'h1f,8'hff,"no mirror 1Fh");
        expect_reg(8'h00,8'hff,"00h reads FFh");expect_reg(8'h01,8'hff,"01h reads FFh");
        expect_reg(8'h10,8'hff,"10h reads FFh");expect_reg(8'h11,8'hff,"11h reads FFh");
        expect_reg(8'h14,8'hff,"no voice at 14h");expect_reg(8'h32,8'hff,"no master at 32h");
        expect_reg(8'h36,8'hff,"no FM at 36h");expect_reg(8'h38,8'hff,"no CD at 38h");expect_reg(8'h3e,8'hff,"no line at 3Eh");
        expect_reg(8'h84,8'hff,"no voice at 84h");expect_reg(8'h8e,8'hff,"no output control at 8Eh");
        set(8'h1f,8'h02);expect_reg(8'h0e,8'h20,"1Fh does not write 0Eh");
        set(8'h14,8'h80);expect_reg(8'h04,8'h6a,"14h does not write voice");
        // Indexes with no register.
        foreach(empty[i])expect_empty(empty[i]);
        expect_reg(8'h0e,8'h20,"output control kept");
        // The index is kept between data accesses.
        out(4,8'h22);in(5,value);check(value==8'hc4,"first read through a kept index");
        in(5,value);check(value==8'hc4,"second read through a kept index");
        out(5,8'h00);in(5,value);check(value==8'h00,"write through a kept index");
        // Reset: only a write at 00h, with any value.
        seen=resets;set(8'h00,8'h00);step(2);check(resets==seen+1,"reset pulse at 00h");expect_defaults("reset at 00h");
        set(8'h04,8'hee);set(8'h0e,8'h22);
        seen=resets;set(8'h00,8'ha5);step(2);check(resets==seen+1,"reset pulse at 00h with A5h");expect_defaults("reset at 00h with A5h");
        set(8'h04,8'hee);
        seen=resets;set(8'h01,8'h00);step(2);check(resets==seen,"01h is not a reset");expect_reg(8'h04,8'hee,"01h kept voice");
        seen=resets;set(8'h10,8'h00);step(2);check(resets==seen,"10h is not a reset");
        seen=resets;set(8'h80,8'h00);step(2);check(resets==seen,"80h is not a reset");expect_reg(8'h04,8'hee,"80h kept voice");
        // A read at 00h does not reset.
        out(4,8'h00);seen=resets;in(5,value);step(2);check(resets==seen && value==8'hff,"read at 00h is not a reset");
        // A disabled mixer leaves the bus and comes back with defaults.
        set(8'h04,8'hee);enabled=0;step(2);
        @(negedge clk);io_addr=16'h225;#1;check(!io_selected,"disabled mixer is not selected");
        enabled=1;step(2);expect_defaults("after re-enable");
        $display("PASS PRO MIXER REGISTERS checks=%0d",checks);
        $finish;
    end
    initial begin #10000000;$fatal(1,"mixer suite timeout");end
endmodule
