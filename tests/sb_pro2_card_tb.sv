// SPDX-License-Identifier: GPL-3.0-or-later
// Whole Sound Blaster Pro 2 composition with the real DSP 3.02 image, loaded
// through the card's own firmware port from program.mem (supplied locally,
// never included). Checks that the blocks work together: port map, DSP,
// mixer, stereo voice, FM and the output levels. Expected levels are computed
// here from decibels, independently of the gain table in the RTL. Not a
// comparison with a real card.
`timescale 1ns/1ps
module sb_pro2_card_tb;
    parameter integer CLOCK_HZ=50000000;
    localparam realtime HALF_NS=500000000.0/CLOCK_HZ;
    reg clk=0;always #(HALF_NS)clk=~clk;
    reg reset_n=0,cold_reset=1,card_enabled=1,requested_bank=0,gameport_enabled=1;
    reg load_start=0,load_bank=0,load_write=0,load_finish=0,load_abort=0;
    reg [12:0] load_addr=0;reg [7:0] load_data=0;reg [31:0] load_expected_crc32=0;
    reg [15:0] io_addr=0;reg io_read=0,io_write=0;reg [7:0] io_wdata=0;
    reg dma_ack=0,dma_from_device=0;reg [7:0] dma_data=0,adc_sample=8'h6b;
    wire active_card,active_bank,configuration_pending,busy,load_error,io_selected,dma_req,irq,midi_tx;
    wire mailbox_overrun,input_filter_high,input_filter_bypass,output_filter_bypass,stereo,record_stereo,adc_read_n;
    wire audio_valid,audio_clipped;
    wire [1:0] bank_valid,input_source,mic_volume;
    wire [12:0] bytes_loaded;
    wire [7:0] io_rdata,dma_rdata;
    wire [5:0] cd_volume,line_volume;
    wire signed [15:0] audio_left,audio_right;
    reg [7:0] image[0:4095];
    reg [31:0] crc;
    integer checks=0,frames=0,peak_left=0,peak_right=0,fm_peak=0;
    sb_pro2_card #(.CLOCK_HZ(CLOCK_HZ),.INTEL_RAM(0)) dut(.*,.io_base(16'h220),.midi_rx(1'b1),.cd_left(16'sd0),.cd_right(16'sd0),
        .buttons_n(4'b1010),.axis_connected(4'd0),.axis_ticks(96'd0));
    function automatic integer magnitude(input signed [15:0] v);
        magnitude=v<0?-v:v;
    endfunction
    always @(posedge clk)if(audio_valid)begin
        frames<=frames+1;
        if(magnitude(audio_left)>peak_left)peak_left<=magnitude(audio_left);
        if(magnitude(audio_right)>peak_right)peak_right<=magnitude(audio_right);
    end
    task automatic check(input bit ok,input string msg);
        if(!ok)$fatal(1,"CHECK %s (left %0d right %0d, peaks %0d %0d)",msg,audio_left,audio_right,peak_left,peak_right);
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
    task automatic send(input byte value);
        byte status;integer limit;limit=CLOCK_HZ/5;
        do begin in(16'h22c,status);limit--;end while(status[7] && limit>0);
        check(!status[7],"DSP ready before write");out(16'h22c,value);
    endtask
    task automatic receive(input byte expected,input string msg);
        byte status,value;integer limit;limit=CLOCK_HZ/100;
        do begin in(16'h22e,status);limit--;end while(!status[7] && limit>0);
        check(status[7],"response arrives");in(16'h22a,value);
        check(value==expected,$sformatf("%s: got %02h expected %02h",msg,value,expected));
    endtask
    task automatic mixer_set(input byte index,input byte value);out(16'h224,index);out(16'h225,value);endtask
    // YM3812 register write through an address/data port pair, with the
    // chip's waits after the address (3.3 us) and after the data (23 us).
    task automatic fm_at(input [15:0] port,input byte index,input byte value);
        out(port,index);microseconds(4);out(port+16'd1,value);microseconds(24);
    endtask
    task automatic fm(input byte index,input byte value);fm_at(16'h220,index,value);endtask
    // Within 3 % of a wanted peak.
    function automatic bit near(input integer got,input integer want);
        near=got*100>=want*97 && got*100<=want*103;
    endfunction
    task automatic wait_irq(input string msg);
        integer limit;byte value;limit=CLOCK_HZ/100;
        while(!irq && limit>0)begin step(1);limit--;end
        check(irq,msg);in(16'h22e,value);
    endtask
    task automatic play(input byte value);
        integer limit;limit=CLOCK_HZ/100;
        while(!dma_req && limit>0)begin step(1);limit--;end
        check(dma_req,"DMA request");
        @(negedge clk);dma_from_device=0;dma_data=value;dma_ack=1;step(1);
        @(negedge clk);dma_ack=0;microseconds(60);
    endtask
    // Let the mix settle, then compare with a level given in decibels.
    task automatic expect_level(input integer code_left,input integer code_right,
            input real db_left,input real db_right,input string msg);
        real want_l,want_r;integer tol_l,tol_r;
        microseconds(80);
        want_l=((code_left-128)*256.0)*(10.0**(db_left/20.0));
        want_r=((code_right-128)*256.0)*(10.0**(db_right/20.0));
        tol_l=3+integer'(magnitude(16'(integer'(want_l)))*0.01);
        tol_r=3+integer'(magnitude(16'(integer'(want_r)))*0.01);
        check(audio_left>=integer'(want_l)-tol_l && audio_left<=integer'(want_l)+tol_l,
            $sformatf("%s: left wanted %0d",msg,integer'(want_l)));
        check(audio_right>=integer'(want_r)-tol_r && audio_right<=integer'(want_r)+tol_r,
            $sformatf("%s: right wanted %0d",msg,integer'(want_r)));
    endtask
    task automatic direct(input byte value);
        send(8'h10);send(value);microseconds(200);
    endtask
    task automatic listen(input integer us);
        microseconds(300);@(negedge clk);peak_left=0;peak_right=0;frames=0;microseconds(us);
    endtask
    initial begin : suite
        byte value;
        if(!$value$plusargs("CRC=%h",crc))$fatal(1,"missing CRC");
        $readmemh("program.mem",image);
        step(5);@(negedge clk);reset_n=1;step(4);
        // The image goes in through the card's own load port.
        @(negedge clk);load_bank=0;load_expected_crc32=crc;load_start=1;step(1);@(negedge clk);load_start=0;
        for(integer address=0;address<4096;address++)begin
            load_addr=13'(address);load_data=image[address];load_write=1;step(1);@(negedge clk);
        end
        load_write=0;load_finish=1;step(1);@(negedge clk);load_finish=0;
        check(bank_valid[0] && !load_error && !busy,"image accepted with its CRC");
        step(4);@(negedge clk);cold_reset=0;step(700);
        check(active_card && !configuration_pending,"card active");
        // Port map of the whole card.
        @(negedge clk);
        io_addr=16'h220;#1;check(io_selected,"base+0 FM");io_addr=16'h224;#1;check(io_selected,"base+4 mixer");
        io_addr=16'h226;#1;check(io_selected,"base+6 DSP reset");io_addr=16'h227;#1;check(!io_selected,"base+7 unused");
        io_addr=16'h228;#1;check(io_selected,"base+8 FM");io_addr=16'h22a;#1;check(io_selected,"base+A DSP data");
        io_addr=16'h22c;#1;check(io_selected,"base+C DSP command");io_addr=16'h22e;#1;check(io_selected,"base+E DSP status");
        io_addr=16'h230;#1;check(!io_selected,"base+10 unused");io_addr=16'h388;#1;check(io_selected,"388h FM");
        io_addr=16'h201;#1;check(io_selected,"201h gameport");
        // What a detection routine sees.
        out(16'h226,1);microseconds(4);out(16'h226,0);receive(8'haa,"DSP reset");
        send(8'he1);receive(3,"DSP version major");receive(2,"DSP version minor");
        in(16'h388,value);check(value==8'h06,"FM status at rest is 06h, an OPL2");
        in(16'h389,value);check(value==8'hff,"FM 389h reads FFh");
        in(16'h38a,value);check(value==8'h06,"FM status at 38Ah");
        in(16'h222,value);check(value==8'h06,"FM status at base+2");
        in(16'h228,value);check(value==8'h06,"FM status at base+8");
        in(16'h229,value);check(value==8'hff,"FM base+9 reads FFh");
        // The usual timer detection, through 388h/389h and through the
        // ports that only see A0 (38Ah/38Bh, base+2/3).
        fm_at(16'h388,8'h04,8'h60);fm_at(16'h388,8'h04,8'h80);
        in(16'h388,value);check(value==8'h06,"FM timer flags clear");
        fm_at(16'h388,8'h02,8'hff);fm_at(16'h388,8'h04,8'h21);microseconds(200);
        in(16'h388,value);check(value==8'hc6,"FM timer 1 expired");
        fm_at(16'h38a,8'h04,8'h60);fm_at(16'h38a,8'h04,8'h80);
        in(16'h38a,value);check(value==8'h06,"FM flags cleared through 38Ah/38Bh");
        fm_at(16'h222,8'h02,8'hff);fm_at(16'h222,8'h04,8'h21);microseconds(200);
        in(16'h388,value);check(value==8'hc6,"FM timer 1 through base+2/base+3");
        fm_at(16'h228,8'h04,8'h60);fm_at(16'h228,8'h04,8'h80);
        in(16'h228,value);check(value==8'h06,"FM flags cleared through base+8/base+9");
        out(16'h224,8'h0e);in(16'h225,value);check(value==8'h00,"mixer output control after reset");
        out(16'h224,8'h22);in(16'h225,value);check(value==8'h88,"mixer master after reset");
        in(16'h201,value);check(value[7:4]==4'b1010,"gameport buttons");
        // Voice level: speaker off is silent; full levels pass the sample exactly.
        direct(8'hc0);expect_level(128,128,0.0,0.0,"speaker off");
        send(8'hd1);mixer_set(8'h04,8'hff);mixer_set(8'h22,8'hff);
        direct(8'hc0);expect_level(8'hc0,8'hc0,0.0,0.0,"full levels");
        check(audio_left==16'sh4000 && audio_right==16'sh4000,"full levels are exact");
        direct(8'h20);expect_level(8'h20,8'h20,0.0,0.0,"negative sample");
        // Each level against its documented attenuation.
        direct(8'hff);
        mixer_set(8'h22,8'hdd);expect_level(255,255,-4.0,-4.0,"master 6");
        mixer_set(8'h22,8'h99);expect_level(255,255,-12.0,-12.0,"master 4");
        mixer_set(8'h22,8'h33);expect_level(255,255,-24.0,-24.0,"master 1");
        mixer_set(8'h22,8'h11);expect_level(255,255,-46.0,-46.0,"master 0");
        mixer_set(8'h22,8'hf5);expect_level(255,255,0.0,-20.0,"master left 7, right 2");
        mixer_set(8'h22,8'hff);
        mixer_set(8'h04,8'hb7);expect_level(255,255,-8.0,-16.0,"voice left 5, right 3");
        mixer_set(8'h22,8'hdd);expect_level(255,255,-12.0,-20.0,"voice and master combine");
        mixer_set(8'h00,8'h00);expect_level(255,255,-24.0,-24.0,"mixer reset: both at level 4");
        // Stereo voice with Creative's sequence; first byte of the stream on the left.
        mixer_set(8'h04,8'hff);mixer_set(8'h22,8'hff);
        mixer_set(8'h0e,8'h02);check(stereo && !output_filter_bypass,"stereo selected");
        send(8'h14);send(0);send(0);play(8'h80);wait_irq("silent byte IRQ");
        send(8'h40);send(8'd200);
        mixer_set(8'h0e,8'h22);check(stereo && output_filter_bypass,"output filter off");
        send(8'h48);send(3);send(0);send(8'h91);
        play(8'he0);play(8'h30);expect_level(8'he0,8'h30,0.0,0.0,"stereo frame 0");
        play(8'h90);play(8'hf0);expect_level(8'h90,8'hf0,0.0,0.0,"stereo frame 1");
        wait_irq("stereo block IRQ");
        mixer_set(8'h0e,8'h00);direct(8'h80);expect_level(128,128,0.0,0.0,"mono again, mid scale");
        // FM through the mix: one mono chip on both channels.
        listen(3000);check(frames>130 && frames<160,"48 kHz frames");
        check(peak_left<=1 && peak_right<=1,"silent mix before a note");
        fm(8'h20,8'h21);fm(8'h23,8'h21);fm(8'h40,8'h3f);fm(8'h43,8'h00);
        fm(8'h60,8'hf0);fm(8'h63,8'hf0);fm(8'h80,8'h0f);fm(8'h83,8'h0f);
        mixer_set(8'h26,8'hff);
        fm(8'hc0,8'h00);fm(8'ha0,8'h98);fm(8'hb0,8'h31);
        listen(6000);fm_peak=peak_left;$display("FM peak at full level: %0d",fm_peak);
        check(fm_peak>1000 && fm_peak<16000 && peak_right==peak_left,"FM on both sides at full level");
        mixer_set(8'h26,8'hf9);listen(6000);
        check(near(peak_left,fm_peak) && near(peak_right,integer'(fm_peak*(10.0**(-12.0/20.0)))),"FM right at level 4 is 12 dB down");
        // Voice and FM add; the master level scales both.
        mixer_set(8'h26,8'hff);direct(8'hc0);listen(6000);
        check(near(peak_left,16384+fm_peak),"voice and FM add");
        mixer_set(8'h22,8'h99);listen(6000);
        check(near(peak_left,integer'((16384+fm_peak)*(10.0**(-12.0/20.0)))),"master scales the sum");
        // The DSP speaker switch mutes the voice, not the FM path.
        // With the note still sounding only the FM remains; then it dies away.
        mixer_set(8'h22,8'hff);send(8'hd3);fm(8'hb0,8'h31);listen(6000);
        check(near(peak_left,fm_peak),"speaker off leaves the FM alone");
        fm(8'hb0,8'h00);microseconds(40000);listen(3000);check(peak_left<=1 && peak_right<=1,"speaker off and key off: silence");
        // Recording reaches the DSP through the card.
        send(8'h20);receive(8'h6b,"direct conversion through the card");
        // A disabled card leaves the bus and is silent.
        @(negedge clk);card_enabled=0;cold_reset=1;step(4);@(negedge clk);cold_reset=0;step(8);
        @(negedge clk);io_addr=16'h22c;#1;check(!io_selected,"disabled card: DSP port not selected");
        io_addr=16'h388;#1;check(!io_selected,"disabled card: FM port not selected");
        check(!active_card && !irq && !dma_req && audio_left==0 && audio_right==0,"disabled card is quiet");
        check(!mailbox_overrun,"no mailbox overrun");
        $display("PASS PRO2 CARD firmware=3.2 clock=%0d checks=%0d",CLOCK_HZ,checks);
        $finish;
    end
    initial begin #3000000000;$fatal(1,"Pro 2 card suite timeout");end
endmodule
