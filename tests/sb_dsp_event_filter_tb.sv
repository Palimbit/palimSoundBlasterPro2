// SPDX-License-Identifier: GPL-3.0-or-later
`timescale 1ns/1ps
module sb_dsp_event_filter_tb;
    parameter integer CLOCK_HZ=50000000,OUTPUT_HZ=384000;
    reg clk=0;always #10 clk=~clk;
    reg reset_n=0,enabled=0,mute=1;reg [7:0] dac_code=128;
    wire signed [31:0] mixed_volts;wire [31:0] frame_tag;wire valid,overrun,clipped;
    sb_dsp_event_filter #(.CLOCK_HZ(CLOCK_HZ),.OUTPUT_HZ(OUTPUT_HZ)) dut(.*);
    integer cycle=0,frames=0,max_queue=0,splits=0;integer events,jobs,trace;bit logging=0,committing;
    reg [7:0] old_code;reg old_mute;
    always @(posedge clk)if(logging)begin
        cycle++;
        if(cycle==1 || dac_code!=old_code || mute!=old_mute)$fdisplay(events,"%0d,%0d,%0d",cycle,dac_code,mute);
        old_code=dac_code;old_mute=mute;
        if(dut.count>max_queue)max_queue=dut.count;if(dut.pushes==2)splits++;
        committing=dut.busy && dut.slot==10;
        #1;
        if(overrun || clipped)$fatal(1,"event filter nominal stress range and capacity");
        if(committing)$fdisplay(jobs,"%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d",cycle,dut.duration,$signed(dut.held)/2912711,dut.held_mute,dut.publish,dut.held_tag,$signed(dut.state[0]),$signed(dut.state[1]),$signed(dut.state[2]));
        if(valid)begin
            if(frame_tag!=frames)$fatal(1,"event filter publication ordering");
            $fdisplay(trace,"%0d,%0d,%0d",frame_tag,cycle,$signed(mixed_volts));frames++;
        end
    end
    task automatic step(input integer n);repeat(n)begin @(posedge clk);#2;end endtask
    task automatic cleared;
        step(2);if(valid || overrun || clipped || mixed_volts!=0 || frame_tag!=0 || dut.count!=0 || dut.busy)$fatal(1,"event filter epoch clear");
    endtask
    initial begin:suite
        reg [31:0] rng;integer countdown,limit;
        events=$fopen("events.csv","w");jobs=$fopen("jobs.csv","w");trace=$fopen("dsp.csv","w");
        $fdisplay(events,"cycle,code,mute");$fdisplay(jobs,"cycle,duration,code,mute,publish,tag,s0,s1,s2");$fdisplay(trace,"tag,cycle,value");
        step(4);@(negedge clk);reset_n=1;enabled=1;logging=1;rng=32'h184bc8d1;countdown=1;
        while(frames<2048)begin
            @(negedge clk);countdown--;
            if(countdown==0)begin
                rng=rng^(rng<<13);rng=rng^(rng>>17);rng=rng^(rng<<5);
                dac_code=rng[7:0];mute=rng[13];countdown=48+int'(rng[21:16]);
            end
        end
        logging=0;enabled=0;cleared();$fclose(events);$fclose(jobs);$fclose(trace);
        // An adversarial source faster than service capacity must fail visibly.
        @(negedge clk);enabled=1;mute=0;limit=300;
        while(!overrun && limit>0)begin @(negedge clk);dac_code=dac_code+1'b1;step(1);limit--;end
        if(!overrun)$fatal(1,"event filter overload is diagnosed");step(2);
        if(valid)$fatal(1,"event filter halts on overload");
        @(negedge clk);reset_n=0;cleared();@(negedge clk);reset_n=1;
        // Disable while a calculation is pending; re-enable starts a fresh tag epoch.
        limit=300;while(!dut.busy && limit>0)begin step(1);limit--;end
        if(!dut.busy)$fatal(1,"event calculation starts after reset");
        @(negedge clk);enabled=0;cleared();@(negedge clk);enabled=1;
        limit=CLOCK_HZ/OUTPUT_HZ+100;while(!valid && limit>0)begin step(1);limit--;end
        if(!valid || frame_tag!=0 || overrun)$fatal(1,"event filter restart tag zero");
        if(splits==0 || max_queue<2)$fatal(1,"event collision coverage");
        $display("PASS DSP EVENT STRESS frames=%0d max_queue=%0d splits=%0d overload_reset=1",frames,max_queue,splits);$finish;
    end
    initial begin #30000000;$fatal(1,"event stress timeout");end
endmodule
