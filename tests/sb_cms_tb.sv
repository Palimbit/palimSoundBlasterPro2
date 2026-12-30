// SPDX-License-Identifier: GPL-3.0-or-later
`timescale 1ns/1ps
module sb_cms_tb;
    parameter integer CLOCK_HZ=50000000;
    integer minor=2;
    localparam realtime HALF_NS=500000000.0/CLOCK_HZ;
    localparam integer BIT_CYCLES=(CLOCK_HZ+15625)/31250;
    reg clk=0;always #(HALF_NS)clk=~clk;
    reg reset_n=0;
    reg [1:0] requested_profile=0;
    wire [1:0] active_profile;
    reg [15:0] io_base=16'h220;
    wire [15:0] io_addr;
    wire io_read,io_write,io_selected,dma_ack,dma_from_device;
    wire [7:0] io_wdata,io_rdata,dma_data,dma_rdata;
    wire dma_req,irq;
    reg [7:0] adc_sample=128,rom_data=0;
    reg midi_rx=1;
    wire midi_tx,mailbox_overrun,oscillator_enable,rom_bank;
    wire [7:0] dac_raw;
    wire [15:0] rom_addr;
    reg cms_enabled=1,gameport_enabled=1;
    reg [3:0] buttons_n=15,axis_connected=15;
    reg [95:0] axis_ticks=0;
    wire opl_read,opl_write,opl_a0,cms_a0;
    wire [1:0] cms_write;
    wire [7:0] sound_wdata;
    reg [7:0] opl_rdata=8'hc6;
    reg sample_enable=0;
    reg signed [15:0] opl_pcm=0,cms0_left=0,cms0_right=0,cms1_left=0,cms1_right=0,aux_pcm=0;
    wire signed [15:0] audio_left,audio_right;
    wire audio_valid,audio_clipped,legacy_unsupported,legacy_underrun;
    reg aen=0,ior_n=1,iow_n=1,dack_n=1;
    reg [19:0] address=0;
    reg [7:0] write_data=0;
    wire [7:0] bus_data;
    wire bus_drive;
    reg [7:0] rom[0:4095];
    integer cycles=0,checks=0,trace,tx_count=0,opl_reads=0,opl_writes=0,cms0_writes=0,cms1_writes=0;
    integer ce_count=0,cases=0;
    bit tx_monitor=0;
    byte tx_bytes[0:63];
    sb_card_isa #(.CLOCK_HZ(CLOCK_HZ),.INTERNAL_CMS(1)) dut(.*);
    assign dma_ack=dut.dma_ack;
    assign dma_from_device=dut.dma_from_device;
    assign dma_rdata=dut.dma_rdata;

    always @(posedge clk)begin
        cycles<=cycles+1;
        if(dut.card.cms.pair.clock_enable)ce_count<=ce_count+1;
    end
    task automatic check(input bit ok,input string message);
        if(!ok)$fatal(1,"CHECK %s case=%0d cycle=%0d",message,cases,cycles);
        checks++;
    endtask
    task automatic step(input integer n);repeat(n)begin @(posedge clk);#1;end endtask
    task automatic wr(input integer port_addr,input byte value);
        @(negedge clk);address=20'(port_addr);write_data=value;iow_n=0;
        step(1);@(negedge clk);iow_n=1;step(2);
    endtask
    task automatic reg_write(input integer chip,input integer regno,input byte value);
        wr(32'h221+chip*2,8'(regno));wr(32'h220+chip*2,value);
    endtask
    task automatic cold;
        @(negedge clk);reset_n=0;step(5);reset_n=1;step(20);
    endtask
    task automatic wait_level(input bit high_level,input bit right_channel);
        integer limit;limit=CLOCK_HZ/20;
        while(((right_channel?audio_right:audio_left)!=0)!=high_level && limit>0)begin step(1);limit--;end
        check(limit>0,"CMS tone transition arrives through ISA and audio mixer");
    endtask
    initial begin:suite
        integer oct,freq,half_period,start_tick,half_a,half_b,noise_changes;
        bit old_level;byte amplitude;
        trace=$fopen("trace.csv","w");$fdisplay(trace,"case,chip,voice,octave,frequency,half_a,half_b");
        requested_profile=2;sample_enable=1;cold();start_tick=ce_count;step(CLOCK_HZ/1000);
        check(ce_count-start_tick>=7158 && ce_count-start_tick<=7160,"CMS 7.15909 MHz enable cadence");
        for(integer chip=0;chip<2;chip++)for(integer voice=0;voice<6;voice++)
        for(integer corner=0;corner<4;corner++)begin
            oct=corner[1]?7:0;freq=corner[0]?255:0;
            amplitude=chip==0?8'h0f:8'hf0;
            cold();reg_write(chip,voice,amplitude);reg_write(chip,8+voice,8'(freq));
            reg_write(chip,16+voice/2,8'(oct<<((voice%2)*4)));
            reg_write(chip,20,8'(1<<voice));reg_write(chip,28,3);step(20);reg_write(chip,28,1);
            wait_level(1,chip==1);start_tick=ce_count;
            check((chip==0?audio_right:audio_left)==0,"CMS chip/voice stereo isolation");
            wait_level(0,chip==1);half_a=ce_count-start_tick;start_tick=ce_count;
            wait_level(1,chip==1);half_b=ce_count-start_tick;
            half_period=(511-freq)<<(8-oct);
            check(half_a>=half_period-1 && half_a<=half_period+1 && half_b>=half_period-1 && half_b<=half_period+1,
                "CMS pitch agrees with documented divider at both octave/frequency rails");
            $fdisplay(trace,"%0d,%0d,%0d,%0d,%0d,%0d,%0d",cases,chip,voice,oct,freq,half_a,half_b);
            reg_write(chip,28,0);step(CLOCK_HZ/100000);
            check(audio_left==0 && audio_right==0,"CMS global enable mutes at zero");cases++;
        end
        // Four noise selections on both chips; modulation smoke, not a silicon oracle.
        for(integer chip=0;chip<2;chip++)for(integer rate=0;rate<4;rate++)begin
            cold();reg_write(chip,0,8'hff);reg_write(chip,8,255);reg_write(chip,16,7);
            reg_write(chip,21,1);reg_write(chip,22,8'(rate));reg_write(chip,28,3);step(20);reg_write(chip,28,1);
            noise_changes=0;old_level=0;
            repeat(CLOCK_HZ/500)begin step(1);if((audio_left!=0)!=old_level)noise_changes++;
                old_level=audio_left!=0;check(audio_left==audio_right,"CMS centered noise has equal stereo output");end
            check(noise_changes>3,"CMS noise is active for each clock selection");cases++;
        end
        // Both chips play simultaneously; independent left/right outputs survive.
        cold();
        for(integer chip=0;chip<2;chip++)begin
            reg_write(chip,0,chip==0?8'h0f:8'hf0);reg_write(chip,8,255);reg_write(chip,16,7);
            reg_write(chip,20,1);reg_write(chip,28,3);step(20);reg_write(chip,28,1);
        end
        wait_level(1,0);wait_level(1,1);cms_enabled=0;step(4);
        check(audio_left==0 && audio_right==0,"CMS jumper disable silences both internal engines");
        $fclose(trace);$display("PASS CMS clock=%0d cases=%0d pitch_cases=48 noise_cases=8 checks=%0d",CLOCK_HZ,cases,checks);$finish;
    end
    initial begin #4000000000;$fatal(1,"CMS suite timeout");end
endmodule
