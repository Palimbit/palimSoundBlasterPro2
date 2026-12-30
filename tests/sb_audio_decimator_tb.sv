// SPDX-License-Identifier: GPL-3.0-or-later
`timescale 1ns/1ps
module sb_audio_decimator_tb;
    parameter integer CLOCK_HZ=50000000,INPUT_HZ=192000,OUTPUT_HZ=48000;
    localparam integer DECIMATION=INPUT_HZ/OUTPUT_HZ,TAPS=48*DECIMATION+1;
    localparam integer ADDRESS_BITS=$clog2(TAPS+DECIMATION),DEPTH=1<<ADDRESS_BITS;
    reg clk=0;always #(500000000.0/CLOCK_HZ)clk=~clk;
    reg reset_n=0,enabled=1,sample_enable=0;
    reg signed [31:0] left_volts=0,right_volts=0;
    wire ready,valid,overrun,clip_left,clip_right,clipped;
    wire signed [31:0] left,right;
    sb_audio_decimator #(.DECIMATION(DECIMATION)) dut(.*);
    integer trace_in,trace_out,epoch=0,segment=0,input_index=0,output_index=0,phase=0,cycles=0;
    integer job_seq[0:99999],job_cycle[0:99999],head=0,tail=0,rate_phase=0,checks=0;
    bit written[0:DEPTH-1];
    reg [ADDRESS_BITS-1:0] consumed_address=0;
    bit monitor=1;
    reg [63:0] previous_output=0;
    always @(posedge clk)begin
        cycles++;
        if(!reset_n || !enabled)begin
            for(integer k=0;k<DEPTH;k++)written[k]=0;
            phase=0;head=0;tail=0;
        end else if(monitor)begin
            if(dut.pipe_valid && dut.pipe_use && !written[consumed_address])$fatal(1,"consumed RAM read belongs to current reset epoch");
            if(dut.request)begin
                if(dut.use_history && !written[dut.read_address])$fatal(1,"consumed RAM read belongs to current reset epoch");
                if(dut.accepted && dut.read_address==dut.write_pointer)$fatal(1,"no read write address collision");
                consumed_address=dut.read_address;
            end
            if(dut.accepted)begin
                written[dut.write_pointer]=1;
                $fdisplay(trace_in,"%0d,%0d,%0d,%0d,%0d",epoch,input_index,segment,$signed(left_volts),$signed(right_volts));
                if(phase==DECIMATION-1)begin
                    job_seq[tail]=input_index;job_cycle[tail]=cycles;tail++;phase=0;
                end else phase++;
                input_index++;
            end
        end
        #2;
        if(reset_n && enabled && monitor)begin
            if(!valid && {left,right}!==previous_output)$fatal(1,"outputs hold between valid samples");
            if(valid)begin
                if(head>=tail || cycles-job_cycle[head]!=TAPS+1)$fatal(1,"one output per group with fixed MAC latency");
                $fdisplay(trace_out,"%0d,%0d,%0d,%0d,%0d,%0d,%0d",epoch,output_index,job_seq[head],$signed(left),$signed(right),clip_left,clip_right);
                head++;output_index++;
            end
            if(overrun)$fatal(1,"nominal cadence does not overrun");
        end
        previous_output={left,right};checks++;
    end
    task automatic step(input integer n);repeat(n)begin @(posedge clk);#3;end endtask
    task automatic restart;
        @(negedge clk);reset_n=0;sample_enable=0;step(4);
        if(ready || valid || left!==0 || right!==0 || overrun)$fatal(1,"reset clears state and pending output");
        @(negedge clk);reset_n=1;step(3);input_index=0;output_index=0;rate_phase=0;
    endtask
    task automatic apply_sample(input integer l,input integer r);
        integer interval;
        rate_phase+=CLOCK_HZ;interval=rate_phase/INPUT_HZ;rate_phase=rate_phase%INPUT_HZ;
        @(negedge clk);if(!ready)$fatal(1,"nominal cadence accepted without stall");
        sample_enable=1;left_volts=l;right_volts=r;step(1);
        @(negedge clk);sample_enable=0;left_volts=~l;right_volts=~r;step(interval-1);
    endtask
    initial begin:suite
        integer f,l,r;reg [31:0] rng;
        trace_in=$fopen("inputs.csv","w");trace_out=$fopen("outputs.csv","w");
        $fdisplay(trace_in,"epoch,index,segment,left,right");$fdisplay(trace_out,"epoch,index,input_index,left,right,clip_l,clip_r");
        restart();segment=0;for(integer i=0;i<512;i++)apply_sample(i==0?268435456:0,0);
        segment=1;for(integer i=0;i<2048;i++)apply_sample(268435456,-268435456);
        for(integer tone=0;tone<5;tone++)begin
            segment=2+tone;
            f=tone==0?1000:tone==1?10000:tone==2?(3*OUTPUT_HZ/8):tone==3?(OUTPUT_HZ-1000):(OUTPUT_HZ/2+2000);
            for(integer i=0;i<8192;i++)begin
                l=$rtoi(134217728.0*$sin(6.283185307179586*f*i/INPUT_HZ));
                r=$rtoi(134217728.0*$cos(6.283185307179586*1000*i/INPUT_HZ));apply_sample(l,r);
            end
        end
        segment=7;rng=32'h1234abcd;
        for(integer i=0;i<4096;i++)begin
            rng=rng^(rng<<13);rng=rng^(rng>>17);rng=rng^(rng<<5);l=$signed(rng)>>>3;
            rng=rng^(rng<<13);rng=rng^(rng>>17);rng=rng^(rng<<5);r=$signed(rng)>>>3;apply_sample(l,r);
        end
        segment=8;for(integer i=0;i<1024;i++)apply_sample(i<512?2113929216:-2113929216,i<512?-2113929216:2113929216);
        step(TAPS+5);if(head!=tail)$fatal(1,"all complete groups produce output");
        epoch=1;restart();segment=9;for(integer i=0;i<1024;i++)apply_sample(0,0);
        step(TAPS+5);if(head!=tail || left!==0 || right!==0)$fatal(1,"dirty RAM cannot leak through reset");
        // Abort a running FIR. Both reset and enable clear the pipeline.
        monitor=0;
        for(integer i=0;i<DECIMATION;i++)begin @(negedge clk);sample_enable=1;left_volts=268435456;step(1);end
        @(negedge clk);sample_enable=0;step(5);@(negedge clk);enabled=0;step(3);
        if(ready || valid || left!==0 || right!==0)$fatal(1,"disable cancels MAC");
        @(negedge clk);enabled=1;step(TAPS+5);if(valid || left!==0)$fatal(1,"cancelled result cannot return");
        for(integer i=0;i<DECIMATION;i++)begin @(negedge clk);sample_enable=1;step(1);end
        @(negedge clk);sample_enable=0;step(5);@(negedge clk);reset_n=0;step(3);
        @(negedge clk);reset_n=1;step(TAPS+5);if(valid || left!==0)$fatal(1,"reset cancels MAC");
        // Dense requests exercise backpressure; denied requests are flagged.
        @(negedge clk);sample_enable=1;step(3*DECIMATION);
        if(!overrun || ready)$fatal(1,"backpressure exposes sticky overrun");
        @(negedge clk);sample_enable=0;enabled=0;step(3);if(overrun || ready || valid)$fatal(1,"disable clears fault");
        $fclose(trace_in);$fclose(trace_out);$display("PASS DECIMATOR clock=%0d in=%0d out=%0d checks=%0d",CLOCK_HZ,INPUT_HZ,OUTPUT_HZ,checks);$finish;
    end
    initial begin #4000000000;$fatal(1,"decimator timeout");end
endmodule
