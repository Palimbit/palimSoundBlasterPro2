// SPDX-License-Identifier: GPL-3.0-or-later
// Two pinned CMS engines -> normalized summed sink currents -> fast RC branch.
// Full-scale public output of ONE chip is -1 equivalent volt for this test.
`timescale 1ns/1ps
module sb_cms_complex_tb;
    parameter integer CLOCK_HZ=50000000,OUTPUT_HZ=384000,STEREO_FOLD=0,RESET_ON_WRITE=0;
    reg clk=0;always #(500000000.0/CLOCK_HZ)clk=~clk;
    reg reset_n=0,filter_reset_n=0,enabled=0,a0=0;reg [1:0] write_strobe=0;reg [7:0] data=0;
    wire signed [15:0] chip0_left,chip0_right,chip1_left,chip1_right;wire clock_enable;
    sb_cms_pair #(.CLOCK_HZ(CLOCK_HZ)) pair(.clk(clk),.reset_n(reset_n),.enabled(1'b1),.write_strobe(write_strobe),.a0(a0),.data(data),
        .chip0_left(chip0_left),.chip0_right(chip0_right),.chip1_left(chip1_left),.chip1_right(chip1_right),.clock_enable(clock_enable));
    function automatic signed [31:0] normalized(input integer a,input integer b);
        longint total;total=(64'(a)+64'(b))*64'sd268435456;
        return -int'((total+64'sd8160)/64'sd16320);
    endfunction
    wire signed [31:0] source_left=normalized(chip0_left,chip1_left);
    wire signed [31:0] source_right=STEREO_FOLD?source_left:normalized(chip0_right,chip1_right);
    wire signed [31:0] left,right;wire valid,overrun,clipped;
    wire filter_enabled=enabled && !(RESET_ON_WRITE && |write_strobe);
    sb_cms_prefilter #(.CLOCK_HZ(CLOCK_HZ),.OUTPUT_HZ(OUTPUT_HZ)) dut(
        .clk(clk),.reset_n(filter_reset_n),.enabled(filter_enabled),.source_left(source_left),.source_right(source_right),
        .left(left),.right(right),.valid(valid),.overrun(overrun),.clipped(clipped));
    integer events,fast,trace,markers,writes;
    integer cycle=0,fast_index=0,out_index=0,stage=0;
    reg capture=0,committing;reg [63:0] previous_raw;
    wire [63:0] raw={chip0_left,chip0_right,chip1_left,chip1_right};
    always @(posedge clk)begin
        if(capture)begin
            cycle++;
            if(cycle==1 || raw!==previous_raw)
                $fdisplay(events,"%0d,%0d,%0d,%0d,%0d,%0d,%0d",cycle,$signed(chip0_left),$signed(chip0_right),$signed(chip1_left),$signed(chip1_right),$signed(source_left),$signed(source_right));
            previous_raw=raw;committing=dut.busy && dut.slot==10;
            #1;
            if(overrun || clipped)$fatal(1,"complex CMS throughput and range");
            if(committing)begin
                if(cycle!=((64'(fast_index)+1)*CLOCK_HZ+1535999)/1536000+25)$fatal(1,"continuous branch cadence under register writes");
                $fdisplay(fast,"%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d",fast_index,dut.long_period?CLOCK_HZ/1536000+1:CLOCK_HZ/1536000,
                    $signed(dut.held_l),$signed(dut.held_r),$signed(dut.state_l[0]),$signed(dut.state_l[1]),$signed(dut.state_l[2]),
                    $signed(dut.state_r[0]),$signed(dut.state_r[1]),$signed(dut.state_r[2]));fast_index++;
            end
            if(valid)begin
                if(cycle!=((64'(out_index)+1)*CLOCK_HZ+OUTPUT_HZ-1)/OUTPUT_HZ+25)$fatal(1,"complex reduced grid cadence");
                $fdisplay(trace,"%0d,%0d,%0d,%0d",out_index,cycle,$signed(left),$signed(right));out_index++;
            end
        end
    end
    task automatic step(input integer n);repeat(n)begin @(posedge clk);#2;end endtask
    task automatic wr(input integer chip,input bit address,input byte value);
        @(negedge clk);a0=address;data=value;write_strobe=2'(1<<chip);step(1);@(negedge clk);write_strobe=0;step(3);
    endtask
    task automatic reg_write(input integer chip,input byte address,input byte value);
        if(capture)$fdisplay(writes,"%0d,%0d,%0d,%0d,%0d",stage,cycle+1,chip,$unsigned(address),$unsigned(value));
        wr(chip,1,address);wr(chip,0,value);
    endtask
    task automatic mark(input integer s);@(negedge clk);stage=s;$fdisplay(markers,"%0d,%0d,%0d",s,cycle+1,out_index);endtask
    task automatic windows(input integer n);integer goal;goal=out_index+n;while(out_index<goal)step(1);endtask
    task automatic all_voices(input bit mixed);
        integer amplitude,octave;
        for(integer chip=0;chip<2;chip++)begin
            reg_write(chip,28,0);
            for(integer voice=0;voice<6;voice++)begin
                amplitude=chip==0?((voice+1)<<4)|(15-voice):((15-2*voice)<<4)|(voice+2);
                reg_write(chip,8'(voice),8'(amplitude));reg_write(chip,8'(8+voice),8'(255-29*voice-11*chip));
            end
            reg_write(chip,16,8'h67);reg_write(chip,17,8'h75);reg_write(chip,18,8'h46);
            reg_write(chip,20,63);reg_write(chip,21,mixed?63:0);reg_write(chip,22,chip==0?8'h0b:8'h04);
            reg_write(chip,28,3);step(20);reg_write(chip,28,1);
        end
    endtask
    initial begin
        events=$fopen("events.csv","w");fast=$fopen("fast.csv","w");trace=$fopen("trace.csv","w");markers=$fopen("markers.csv","w");writes=$fopen("writes.csv","w");
        $fdisplay(events,"cycle,c0l,c0r,c1l,c1r,left,right");$fdisplay(fast,"index,cycles,in_l,in_r,s0l,s1l,s2l,s0r,s1r,s2r");
        $fdisplay(trace,"index,cycle,left,right");$fdisplay(markers,"stage,cycle,output_index");$fdisplay(writes,"stage,cycle,chip,address,value");
        step(5);@(negedge clk);reset_n=1;step(12);
        reg_write(0,0,8'h0f);reg_write(0,8,255);reg_write(0,16,7);reg_write(0,20,1);reg_write(0,28,3);step(20);reg_write(0,28,1);step(CLOCK_HZ/500);
        @(negedge clk);filter_reset_n=1;enabled=1;capture=1;cycle=0;stage=0;
        $fdisplay(markers,"0,1,0");windows(2048);
        mark(1);all_voices(0);windows(4096);
        for(integer noise=0;noise<4;noise++)begin
            mark(2+noise);reg_write(1,28,0);reg_write(0,28,0);
            for(integer voice=0;voice<6;voice++)reg_write(0,8'(voice),voice==0?8'hff:0);
            reg_write(0,8,255);reg_write(0,16,7);reg_write(0,20,0);reg_write(0,21,1);reg_write(0,22,8'(noise));reg_write(0,28,3);step(20);reg_write(0,28,1);windows(2048);
        end
        mark(6);all_voices(1);windows(4096);
        mark(7);
        for(integer j=0;j<128;j++)begin
            reg_write(j%2,8'(j%6),8'((29*j)^183));reg_write(j%2,8'(8+j%6),8'(17*j+3));
            reg_write(j%2,8'(16+(j%6)/2),8'((j&7)|((7-(j&7))<<4)));
            reg_write(j%2,20,j%7==0?0:8'((1<<(j%6))|33));reg_write(j%2,21,8'(j*7));reg_write(j%2,22,8'(j%16));
            reg_write(j%2,28,j%13==0?0:1);windows(64);
        end
        mark(8);reg_write(0,28,0);reg_write(1,28,0);windows(256);
        mark(9);for(integer chip=0;chip<2;chip++)begin reg_write(chip,20,63);reg_write(chip,21,63);reg_write(chip,28,1);end
        windows(1024);
        capture=0;@(negedge clk);enabled=0;step(3);
        if(valid || left!=0 || right!=0 || overrun || clipped)$fatal(1,"final disable clears branch");
        $fclose(events);$fclose(fast);$fclose(trace);$fclose(markers);$fclose(writes);
        $display("PASS COMPLEX CMS clock=%0d rate=%0d outputs=%0d fast=%0d stages=10",CLOCK_HZ,OUTPUT_HZ,out_index,fast_index);$finish;
    end
    initial begin #250000000;$fatal(1,"complex CMS timeout");end
endmodule
