// SPDX-License-Identifier: GPL-3.0-or-later
`timescale 1ns/1ps
module sb_audio_aperture_tb;
    parameter integer CLOCK_HZ=50000000,OUTPUT_HZ=192000;
    localparam integer MAX_COUNT=(CLOCK_HZ+OUTPUT_HZ-1)/OUTPUT_HZ;
    localparam integer SW=32+$clog2(MAX_COUNT);
    reg clk=0;always #(500000000.0/CLOCK_HZ)clk=~clk;
    reg reset_n=0,enabled=1;
    reg signed [31:0] source_left=0,source_right=0;
    wire signed [31:0] left,right;wire valid;wire [15:0] window_cycles;
    sb_audio_aperture #(.CLOCK_HZ(CLOCK_HZ),.OUTPUT_HZ(OUTPUT_HZ)) dut(.*);
    integer events,outputs,epoch=0,cycle=0,index=0,old_l=0,old_r=0;
    reg capture=0;
    task automatic tick(input integer a,input integer b);
        longint close_cycle,previous_close;integer prev_l,prev_r;
        @(negedge clk);source_left=a;source_right=b;
        if(capture && (cycle==0 || a!=old_l || b!=old_r))
            $fdisplay(events,"%0d,%0d,%0d,%0d",epoch,cycle+1,a,b);
        old_l=a;old_r=b;prev_l=left;prev_r=right;
        @(posedge clk);#1;
        if(capture)begin
            cycle++;
            close_cycle=((64'(index)+1)*CLOCK_HZ+OUTPUT_HZ-1)/OUTPUT_HZ;
            previous_close=(64'(index)*CLOCK_HZ+OUTPUT_HZ-1)/OUTPUT_HZ;
            if(valid !== (cycle==close_cycle+SW))$fatal(1,"aperture count phase and fixed divider latency");
            if(valid)begin
                if(window_cycles!=close_cycle-previous_close)$fatal(1,"aperture interval metadata");
                $fdisplay(outputs,"%0d,%0d,%0d,%0d,%0d,%0d",epoch,index,cycle,window_cycles,$signed(left),$signed(right));index++;
            end else if(left!==prev_l || right!==prev_r)$fatal(1,"aperture holds output without valid");
        end
    endtask
    task automatic clear_epoch(input integer next_epoch,input bit use_disable);
        capture=0;@(negedge clk);if(use_disable)enabled=0;else reset_n=0;
        repeat(3)begin @(posedge clk);#1;end
        if(valid!==0 || left!==0 || right!==0 || window_cycles!==0)$fatal(1,"reset disable clears aperture and divider");
        enabled=1;reset_n=1;
        epoch=next_epoch;cycle=0;index=0;capture=1;
    endtask
    task automatic run_epoch(input integer windows,input bit stimulus);
        longint end_cycle,native_phase,native_mod,window,start_window,end_window;
        integer a,b,segment,native_index,local_position;reg [31:0] rng;
        end_cycle=(64'(windows)*CLOCK_HZ+OUTPUT_HZ-1)/OUTPUT_HZ+SW;
        native_phase=0;native_mod=72*64'(CLOCK_HZ);native_index=0;a=0;b=0;rng=32'hfeb12345;
        for(longint t=1;t<=end_cycle;t++)begin
            window=((t-1)*OUTPUT_HZ)/CLOCK_HZ;
            if(stimulus)begin
                segment=window<64?0:window<320?1:window<832?2:window<1344?3:window<1856?4:window<2368?5:window<2880?6:7;
                native_phase+=segment==4?72*64'd7159090:64'd3579545;
                if(native_phase>=native_mod)begin
                    native_phase-=native_mod;native_index++;
                    if(segment==2 || segment==3)begin
                        a=$rtoi(134217728.0*$sin(6.283185307179586*(segment==2?1000:18000)*native_index*72.0/3579545.0));
                        b=$rtoi(67108864.0*$cos(6.283185307179586*1000*native_index*72.0/3579545.0));
                    end else if(segment==4)begin a=native_index[0]?268435456:0;b=native_index%17==0?-268435456:0;end
                end
                if(segment==0)begin a=0;b=0;end
                if(segment==1)begin a=268435456;b=-268435456;end
                if(segment==5)begin
                    rng=rng^(rng<<13);rng=rng^(rng>>17);rng=rng^(rng<<5);
                    if(rng[4:0]==0)begin a=$signed(rng);b=$signed({rng[15:0],rng[31:16]});end
                end
                if(segment==6)begin
                    start_window=(window*CLOCK_HZ+OUTPUT_HZ-1)/OUTPUT_HZ;
                    end_window=((window+1)*CLOCK_HZ+OUTPUT_HZ-1)/OUTPUT_HZ;
                    local_position=t-start_window;
                    a=local_position<=(end_window-start_window)/2?1:0;b=-a;
                end
                if(segment==7)begin a=window[6]?-2147483648:2147483647;b=window[6]?2147483647:-2147483648;end
            end
            tick(a,b);
        end
        if(index!=windows)$fatal(1,"complete aperture output count");
    endtask
    initial begin
        events=$fopen("events.csv","w");outputs=$fopen("outputs.csv","w");
        $fdisplay(events,"epoch,cycle,left,right");$fdisplay(outputs,"epoch,index,cycle,window_cycles,left,right");
        clear_epoch(0,0);run_epoch(3328,1);
        // Cancel a divider operation at a known boundary, then test silence.
        capture=0;while(!dut.boundary)tick(-2147483648,2147483647);tick(-2147483648,2147483647);
        clear_epoch(1,0);run_epoch(256,0);
        capture=0;while(!dut.boundary)tick(2147483647,-2147483648);tick(2147483647,-2147483648);
        clear_epoch(2,1);run_epoch(256,0);
        $fclose(events);$fclose(outputs);$display("PASS APERTURE clock=%0d rate=%0d outputs=3840",CLOCK_HZ,OUTPUT_HZ);$finish;
    end
    initial begin #100000000;$fatal(1,"aperture timeout");end
endmodule
