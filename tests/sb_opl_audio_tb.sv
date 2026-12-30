// SPDX-License-Identifier: GPL-3.0-or-later
`timescale 1ns/1ps
module sb_opl_audio_tb;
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
    reg [1:0] opl_volume=0;
    wire iochrdy,opl_error,opl_pcm_valid;
    wire signed [15:0] opl_pcm;
    reg signed [15:0] cms0_left=0,cms0_right=0,cms1_left=0,cms1_right=0,aux_pcm=0;
    wire signed [15:0] audio_left,audio_right;
    wire audio_valid,audio_clipped,legacy_unsupported,legacy_underrun;
    reg aen=0,ior_n=1,iow_n=1,dack_n=1;
    reg [19:0] address=0;
    reg [7:0] write_data=0;
    wire [7:0] bus_data;
    wire bus_drive;
    reg [7:0] rom[0:4095];
    integer cycles=0,checks=0,trace,tx_count=0,opl_reads=0,opl_writes=0,cms0_writes=0,cms1_writes=0;
    integer bad_direction=0,bad_adc=0;
    bit tx_monitor=0;
    byte tx_bytes[0:63];
    sb_card_opl_system #(.CLOCK_HZ(CLOCK_HZ),.INTERNAL_CMS(1)) dut(.*);

    integer samples=0,total_samples=0,nonzero=0,last_sample=-1,waited=0,max_wait=0;
    bit recording=0;
    localparam integer SAMPLE_FLOOR=int'((64'(CLOCK_HZ)*72)/3579545);
    always @(posedge clk)begin
        cycles<=cycles+1;
        if(oscillator_enable)rom_data<=rom_addr<4096?rom[rom_addr[11:0]]:8'hff;
        #1;
        if(audio_valid)begin
            total_samples++;
            if(recording)begin
                samples++;
                if(audio_left!=0)nonzero++;
                check(audio_left==audio_right && audio_left==opl_pcm,"real OPL2 reaches both mixer channels without stale sample");
                if(last_sample>=0)check(cycles-last_sample==SAMPLE_FLOOR || cycles-last_sample==SAMPLE_FLOOR+1,"OPL rational audio cadence");
                last_sample=cycles;
                $fdisplay(trace,"%0d,%0d,%0d",samples,cycles,$signed(audio_left));
            end
        end
    end
    task automatic check(input bit ok,input string msg);
        if(!ok)$fatal(1,"CHECK %s cycle=%0d pc=%04h",msg,cycles,rom_addr);
        checks++;
    endtask
    task automatic step(input integer n);repeat(n)begin @(posedge clk);#2;end endtask
    task automatic access_port(input integer addr,input bit writing,input byte data,output byte value,input integer hold=1);
        integer limit;waited=0;limit=CLOCK_HZ/100;
        @(negedge clk);address=20'(addr);write_data=data;ior_n=writing;iow_n=!writing;#2;
        while(!iochrdy && limit>0)begin step(1);limit--;waited++;end
        check(limit>0,"ISA operation completes despite startup/backpressure");
        if(waited>max_wait)max_wait=waited;
        value=bus_data;check(writing || bus_drive,"ready ISA read drives valid byte");step(hold);
        check(writing || bus_data==value,"long read retains returned OPL status");
        @(negedge clk);ior_n=1;iow_n=1;step(1);
    endtask
    task automatic wr(input integer off,input byte data);byte ignored;access_port(32'(io_base)+off,1,data,ignored);endtask
    task automatic rd(input integer off,output byte value);access_port(32'(io_base)+off,0,0,value);endtask
    task automatic send(input byte data);
        byte value;integer limit;limit=CLOCK_HZ/100;
        do begin rd(12,value);limit--;end while(value[7] && limit>0);
        check(!value[7],"DSP accepts command while FM is independent");wr(12,data);
    endtask
    task automatic receive(input byte expected);
        byte value,status;integer limit;limit=CLOCK_HZ/100;
        do begin rd(14,status);limit--;end while(!status[7] && limit>0);
        check(status[7],"DSP reply arrives");rd(10,value);check(value==expected,"DSP reply through waiting ISA adapter");
    endtask
    task automatic boot;
        wr(6,1);step(CLOCK_HZ/250000);wr(6,0);receive(8'haa);send(8'hd3);step(CLOCK_HZ/10000);
    endtask
    task automatic fm(input byte regno,input byte value,input bit alias_pair=0);
        byte ignored;
        access_port(alias_pair?32'h228:32'h388,1,regno,ignored,5);
        access_port(alias_pair?32'h229:32'h389,1,value,ignored,5);
    endtask
    initial begin:suite
        byte value;integer before_samples,limit,nz;
        if($value$plusargs("MINOR=%d",minor))begin end
        $readmemh("program.mem",rom);trace=$fopen("trace.csv","w");$fdisplay(trace,"sample,cycle,pcm");
        requested_profile=minor==1?1:0;step(6);reset_n=1;
        access_port(32'h388,0,0,value,8);check(value==6,"real OPL2 idle status after initial clear");
        check(waited>=240,"first OPL access waits for existing initial register clear");
        access_port(32'h389,0,0,value);check(value==8'hff && waited==0,"write-only OPL data port returns FF immediately");
        boot();send(8'he1);receive(2);receive(8'(minor));
        fm(4,8'h60);fm(4,8'h80);fm(2,8'hff);fm(4,1);
        repeat(20)begin access_port(32'h228,0,0,value);check(value==6,"polling never invents timer overflow");end
        step(CLOCK_HZ/10000);access_port(32'h388,0,0,value);check(value==8'hc6,"real timer1 expiry through alias bridge");
        fm(4,8'h80);fm(4,0);access_port(32'h228,0,0,value);check(value==6,"timer flags cleared");
        fm(3,8'hff);fm(4,2);step(CLOCK_HZ/2500);access_port(32'h388,0,0,value);check(value==8'ha6,"real timer2 expiry");
        fm(4,8'h80);fm(4,0);
        // Sustained two-operator tone: FNUM=580, block=4, approximately 440 Hz.
        fm(1,8'h20);fm(8,0);fm(8'h20,1);fm(8'h23,1,1);
        fm(8'h40,8'h3f);fm(8'h43,0,1);fm(8'h60,8'hf0);fm(8'h63,8'hf0,1);
        fm(8'h80,8'h77);fm(8'h83,8'h77,1);fm(8'hc0,1);fm(8'ha0,8'h44,1);fm(8'hb0,8'h32);
        before_samples=total_samples;while(total_samples-before_samples<200)step(1);
        recording=1;while(samples<4096)step(1);recording=0;
        check(nonzero>3000,"existing OPL2 synthesizer produces actual PCM");
        // DSP reset must leave the FM voice programmed and running.
        boot();before_samples=total_samples;nz=0;
        while(total_samples-before_samples<200)begin step(1);if(audio_valid && audio_left!=0)nz++;end
        check(nz>150,"DSP port reset preserves FM voice");
        opl_volume=3;step(CLOCK_HZ/1000);check(opl_pcm==0 && audio_left==0 && audio_right==0,"external OPL mute reaches mixer");
        opl_volume=0;step(CLOCK_HZ/1000);
        // A whole-machine reset clears FM controls and state, unlike DSP reset.
        reset_n=0;step(5);reset_n=1;access_port(32'h388,0,0,value);check(value==6,"cold reset clears OPL timer status");
        boot();step(CLOCK_HZ/1000);check(opl_pcm==0,"cold reset removes previous FM tone");
        check(!opl_error && !dut.next_valid && !mailbox_overrun,"no backend error, passthrough leak or mailbox overrun");
        requested_profile=3;reset_n=0;step(4);reset_n=1;step(20);
        check(!io_selected && !bus_drive && !dma_req && !irq && audio_left==0 && audio_right==0,"disabled card releases bus and sound");
        $fclose(trace);$display("PASS OPL AUDIO minor=%0d clock=%0d samples=%0d nonzero=%0d max_wait=%0d checks=%0d",minor,CLOCK_HZ,samples,nonzero,max_wait,checks);$finish;
    end
    initial begin #1000000000;$fatal(1,"OPL integrated suite timeout");end
endmodule
