// SPDX-License-Identifier: GPL-3.0-or-later
`timescale 1ns/1ps
module sb_mic_linear_tb;
    parameter integer CLOCK_HZ=50000000;
    reg clk=0;always #(500000000.0/CLOCK_HZ)clk=~clk;
    reg reset_n=0,enabled=0;reg signed [31:0] source_volts=0;
    wire valid,overrun,state_clipped,adc_clipped;wire signed [31:0] microphone_volts;wire [7:0] adc_sample;wire [31:0] frame_tag;
    sb_mic_linear #(.CLOCK_HZ(CLOCK_HZ)) dut(.*);
    integer cycle=0,epoch=0,frames=0,last_index=-1,last_source=1,events,trace;longint sample_index;real value;
    always @(negedge clk)if(enabled)begin
        sample_index=(64'(cycle)*48000)/64'(CLOCK_HZ);
        if(epoch==1)value=0.0;
        else if(sample_index<256)value=0.0;
        else if(sample_index<768)value=0.005*$sin(6.283185307179586*1000.0*real'(sample_index)/48000.0);
        else if(sample_index<1024)value=0.01;
        else if(sample_index<1536)value=0.05*$sin(6.283185307179586*1000.0*real'(sample_index)/48000.0);
        else if(sample_index<1792)value=-0.02;
        else value=0.0;
        source_volts=value<0 ? -integer'($floor(-value*268435456.0+0.5)) : integer'($floor(value*268435456.0+0.5));
    end
    always @(posedge clk)begin
        if(enabled && reset_n)begin
            cycle++;
            if(cycle==1 || source_volts!=last_source)$fdisplay(events,"%0d,%0d,%0d",epoch,cycle,$signed(source_volts));
            last_source=source_volts;
        end
        #1;
        if(enabled && reset_n)begin
            if(overrun || state_clipped)$fatal(1,"microphone capacity and state range");
            if(valid)begin
                if(frame_tag!=frames)$fatal(1,"microphone frame sequence");
                $fdisplay(trace,"%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d",epoch,frame_tag,cycle,$signed(microphone_volts),adc_sample,adc_clipped,$signed(dut.state[0]),$signed(dut.state[1]),$signed(dut.state[2]),$signed(dut.state[3]),$signed(dut.state[4]));frames++;
                if(epoch==1 && frames==1024)begin $fclose(events);$fclose(trace);$display("PASS MIC clock=%0d initial_frames=65536 restart_frames=1024",CLOCK_HZ);$finish;end
            end
        end
    end
    initial begin
        events=$fopen("events.csv","w");trace=$fopen("trace.csv","w");
        $fdisplay(events,"epoch,cycle,source");$fdisplay(trace,"epoch,tag,cycle,volts,adc,clipped,s0,s1,s2,s3,s4");
        repeat(4)@(posedge clk);#2;reset_n=1;enabled=1;
        while(frames<65536)begin @(posedge clk);#2;end
        while(!dut.busy)begin @(posedge clk);#2;end
        @(negedge clk);enabled=0;repeat(3)@(posedge clk);#2;reset_n=0;repeat(3)@(posedge clk);#2;
        cycle=0;frames=0;epoch=1;source_volts=0;last_source=1;reset_n=1;enabled=1;
    end
    initial begin #100000000;$fatal(1,"microphone timeout");end
endmodule
