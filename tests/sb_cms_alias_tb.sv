// SPDX-License-Identifier: GPL-3.0-or-later
// Isolated experiment: pinned CMS -> existing aperture -> existing mixer.
// One active voice is normalized to -1 equivalent volt for analysis only.
`timescale 1ns/1ps
module sb_cms_alias_tb;
    parameter integer CLOCK_HZ=50000000,SAMPLE_HZ=192000,CMS_HZ=7159090,BYPASS=0;
    localparam integer WINDOWS=16384;
    reg clk=0;always #(500000000.0/CLOCK_HZ)clk=~clk;
    reg reset_n=0,run=0,a0=0;reg [1:0] write_strobe=0;reg [7:0] data=0;
    wire signed [15:0] chip0_left,chip0_right,chip1_left,chip1_right;
    wire clock_enable;
    sb_cms_pair #(.CLOCK_HZ(CLOCK_HZ),.CMS_CLOCK_HZ(CMS_HZ)) pair(
        .clk(clk),.reset_n(reset_n),.enabled(1'b1),.write_strobe(write_strobe),.a0(a0),.data(data),
        .chip0_left(chip0_left),.chip0_right(chip0_right),.chip1_left(chip1_left),.chip1_right(chip1_right),.clock_enable(clock_enable));
    wire signed [31:0] source_left=chip0_left!=0?-32'sd268435456:32'sd0;
    wire signed [31:0] ap_left,ap_right,left_volts,right_volts;
    wire ap_valid,mix_valid,mix_ready,overrun,clipped;wire [15:0] window_cycles;
    sb_audio_aperture #(.CLOCK_HZ(CLOCK_HZ),.OUTPUT_HZ(SAMPLE_HZ)) aperture(
        .clk(clk),.reset_n(reset_n),.enabled(run),.source_left(source_left),.source_right(32'sd0),
        .left(ap_left),.right(ap_right),.valid(ap_valid),.window_cycles(window_cycles));
    sb_mixer_equiv #(.SAMPLE_HZ(SAMPLE_HZ)) mixer(
        .clk(clk),.reset_n(reset_n),.enabled(run),.sample_enable(ap_valid),
        .dsp_volts(32'sd0),.opl_volts(32'sd0),.cms_left_equiv_volts(ap_left),.cms_right_equiv_volts(ap_right),
        .ready(mix_ready),.valid(mix_valid),.overrun(overrun),.clipped(clipped),.left_volts(left_volts),.right_volts(right_volts));
    integer cycle=0,ap_index=0,mix_index=0,pending=0,held_l=0,held_r=0;
    integer events,averages,trace,old_source=0,last_transition=0,transitions=0;
    always @(posedge clk)begin
        if(run)begin
            cycle++;
            if(chip0_left!=0 && chip0_left!=2688)$fatal(1,"single CMS voice public amplitude");
            if(chip0_right!=0 || chip1_left!=0 || chip1_right!=0)$fatal(1,"CMS source isolation");
            if(cycle==1 || source_left!=old_source)begin
                $fdisplay(events,"%0d,%0d",cycle,$signed(source_left));
                if(cycle!=1)begin
                    if(last_transition!=0 && (cycle-last_transition < (512*64'(CLOCK_HZ))/7159090-1 ||
                        cycle-last_transition > (512*64'(CLOCK_HZ)+7159089)/7159090+1))$fatal(1,"CMS public tone cadence");
                    last_transition=cycle;transitions++;
                end
                old_source=source_left;
            end
            if(ap_valid)begin
                if(!mix_ready)$fatal(1,"native aperture supplies enough mixer cycles");
                held_l=ap_left;held_r=ap_right;pending=ap_index-1;
            end
            #1;
            if(ap_valid)begin
                $fdisplay(averages,"%0d,%0d,%0d,%0d,%0d",ap_index,cycle,window_cycles,$signed(ap_left),$signed(ap_right));ap_index++;
            end
            if(mix_valid)begin
                if(pending!=mix_index || overrun || clipped)$fatal(1,"native mixer transaction sequence");
                $fdisplay(trace,"%0d,%0d,%0d,%0d,%0d,%0d",mix_index,cycle,held_l,held_r,BYPASS?held_l:$signed(left_volts),$signed(right_volts));mix_index++;
            end
        end
    end
    task automatic step(input integer n);repeat(n)begin @(posedge clk);#2;end endtask
    task automatic wr(input bit address,input byte value);
        @(negedge clk);a0=address;data=value;write_strobe=1;step(1);
        @(negedge clk);write_strobe=0;step(3);
    endtask
    task automatic reg_write(input byte address,input byte value);wr(1,address);wr(0,value);endtask
    initial begin
        events=$fopen("events.csv","w");averages=$fopen("averages.csv","w");trace=$fopen("trace.csv","w");
        $fdisplay(events,"cycle,left");$fdisplay(averages,"index,cycle,window_cycles,left,right");$fdisplay(trace,"index,cycle,input_l,input_r,left,right");
        step(5);@(negedge clk);reset_n=1;step(12);
        reg_write(0,8'h0f);reg_write(8,255);reg_write(16,7);reg_write(20,1);reg_write(28,3);step(20);reg_write(28,1);
        step(CLOCK_HZ/500);@(negedge clk);run=1;
        while(mix_index<WINDOWS)step(1);
        if(transitions<100)$fatal(1,"sustained CMS tone evidence");
        @(negedge clk);run=0;step(3);
        if(ap_valid || mix_valid || left_volts!=0 || right_volts!=0)$fatal(1,"isolated experiment disable clear");
        $fclose(events);$fclose(averages);$fclose(trace);
        $display("PASS CMS ALIAS clock=%0d rate=%0d windows=%0d transitions=%0d",CLOCK_HZ,SAMPLE_HZ,WINDOWS,transitions);$finish;
    end
    initial begin #200000000;$fatal(1,"CMS alias experiment timeout");end
endmodule
