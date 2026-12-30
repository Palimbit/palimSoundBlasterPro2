// SPDX-License-Identifier: GPL-3.0-or-later
// Isolated pinned CMS and authored fast branch; no firmware or machine.
`timescale 1ns/1ps
module sb_cms_prefilter_tb;
    parameter integer CLOCK_HZ=50000000,OUTPUT_HZ=384000,SYNTHETIC=0;
    reg clk=0;always #(500000000.0/CLOCK_HZ)clk=~clk;
    reg reset_n=0,filter_reset_n=0,enabled=0,a0=0;reg [1:0] write_strobe=0;reg [7:0] data=0;
    wire signed [15:0] chip0_left,chip0_right,chip1_left,chip1_right;wire clock_enable;
    sb_cms_pair #(.CLOCK_HZ(CLOCK_HZ)) pair(.clk(clk),.reset_n(reset_n),.enabled(1'b1),
        .write_strobe(write_strobe),.a0(a0),.data(data),.chip0_left(chip0_left),.chip0_right(chip0_right),
        .chip1_left(chip1_left),.chip1_right(chip1_right),.clock_enable(clock_enable));
    reg signed [31:0] generated_l=0,generated_r=0;
    wire signed [31:0] source_left=SYNTHETIC?generated_l:(chip0_left!=0?-32'sd268435456:32'sd0);
    wire signed [31:0] source_right=SYNTHETIC?generated_r:32'sd0;
    wire signed [31:0] left,right;wire valid,overrun,clipped;
    sb_cms_prefilter #(.CLOCK_HZ(CLOCK_HZ),.OUTPUT_HZ(OUTPUT_HZ)) dut(
        .clk(clk),.reset_n(filter_reset_n),.enabled(enabled),.source_left(source_left),.source_right(source_right),
        .left(left),.right(right),.valid(valid),.overrun(overrun),.clipped(clipped));
    integer events,fast,trace,epoch=0,cycle=0,fast_index=0,out_index=0,old_l=0,old_r=0;
    reg capture=0;reg committing;
    always @(posedge clk)begin
        if(capture)begin
            cycle++;
            if(!SYNTHETIC && chip0_left!=0 && chip0_left!=2688)$fatal(1,"native voice level");
            if(cycle==1 || source_left!=old_l || source_right!=old_r)
                $fdisplay(events,"%0d,%0d,%0d,%0d",epoch,cycle,$signed(source_left),$signed(source_right));
            old_l=source_left;old_r=source_right;
            committing=dut.busy && dut.slot==10;
            #1;
            if(overrun || clipped)$fatal(1,"fast branch nominal throughput and range");
            if(committing)begin
                if(cycle!=((64'(fast_index)+1)*CLOCK_HZ+1535999)/1536000+25)$fatal(1,"fast branch timestamp and latency");
                $fdisplay(fast,"%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d",epoch,fast_index,dut.long_period?CLOCK_HZ/1536000+1:CLOCK_HZ/1536000,
                    $signed(dut.held_l),$signed(dut.held_r),$signed(dut.state_l[0]),$signed(dut.state_l[1]),$signed(dut.state_l[2]),
                    $signed(dut.state_r[0]),$signed(dut.state_r[1]),$signed(dut.state_r[2]));fast_index++;
            end
            if(valid)begin
                if(cycle!=((64'(out_index)+1)*CLOCK_HZ+OUTPUT_HZ-1)/OUTPUT_HZ+25)$fatal(1,"reduced grid timestamp and latency");
                $fdisplay(trace,"%0d,%0d,%0d,%0d,%0d",epoch,out_index,cycle,$signed(left),$signed(right));out_index++;
            end
        end
    end
    task automatic step(input integer n);repeat(n)begin @(posedge clk);#2;end endtask
    task automatic wr(input bit address,input byte value);
        @(negedge clk);a0=address;data=value;write_strobe=1;step(1);@(negedge clk);write_strobe=0;step(3);
    endtask
    task automatic reg_write(input byte address,input byte value);wr(1,address);wr(0,value);endtask
    task automatic clear_epoch(input integer next_epoch,input bit by_disable);
        capture=0;@(negedge clk);enabled=by_disable?0:1;filter_reset_n=by_disable?1:0;step(3);
        if(valid || left!=0 || right!=0 || overrun || clipped || dut.state_l[0]!=0 || dut.state_r[1]!=0)$fatal(1,"branch reset disable clear");
        enabled=1;filter_reset_n=1;epoch=next_epoch;cycle=0;fast_index=0;out_index=0;capture=1;
    endtask
    task automatic run_epoch(input integer windows,input bit stimulate);
        longint last,window;reg [31:0] rng;
        last=(64'(windows)*CLOCK_HZ+OUTPUT_HZ-1)/OUTPUT_HZ+25;rng=32'h1f98cae7;
        for(longint t=1;t<=last;t++)begin
            @(negedge clk);window=((t-1)*OUTPUT_HZ)/CLOCK_HZ;
            if(SYNTHETIC)begin
                if(!stimulate)begin generated_l=0;generated_r=0;end
                else if(window<512)begin generated_l=-268435456;generated_r=134217728;end
                else if(window<1024)begin
                    rng=rng^(rng<<13);rng=rng^(rng>>17);rng=rng^(rng<<5);
                    if(rng[4:0]==0)begin generated_l=$signed(rng);generated_r=$signed({rng[15:0],rng[31:16]});end
                end else if(window<1536)begin generated_l=window[5]?32'sh80000000:32'sh7fffffff;generated_r=-generated_l;end
                else begin generated_l=t[0]?268435456:0;generated_r=t%17==0?-268435456:0;end
            end
            step(1);
        end
        if(out_index!=windows)$fatal(1,"complete prefilter output count");
    endtask
    initial begin
        events=$fopen("events.csv","w");fast=$fopen("fast.csv","w");trace=$fopen("trace.csv","w");
        $fdisplay(events,"epoch,cycle,left,right");$fdisplay(fast,"epoch,index,cycles,in_l,in_r,s0l,s1l,s2l,s0r,s1r,s2r");$fdisplay(trace,"epoch,index,cycle,left,right");
        step(5);@(negedge clk);reset_n=1;step(12);
        reg_write(0,8'h0f);reg_write(8,255);reg_write(16,7);reg_write(20,1);reg_write(28,3);step(20);reg_write(28,1);step(CLOCK_HZ/500);
        clear_epoch(0,0);run_epoch(SYNTHETIC?2048:16384,1);
        if(SYNTHETIC)begin
            capture=0;while(!dut.busy)step(1);clear_epoch(1,0);run_epoch(256,0);
            capture=0;generated_l=-268435456;generated_r=268435456;while(!dut.busy)step(1);clear_epoch(2,1);run_epoch(256,0);
        end
        capture=0;@(negedge clk);enabled=0;step(3);
        $fclose(events);$fclose(fast);$fclose(trace);$display("PASS CMS PREFILTER clock=%0d output=%0d synthetic=%0d",CLOCK_HZ,OUTPUT_HZ,SYNTHETIC);$finish;
    end
    initial begin #200000000;$fatal(1,"prefilter timeout");end
endmodule
