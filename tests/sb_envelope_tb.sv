// SPDX-License-Identifier: GPL-3.0-or-later
// Observe actual state/output; the independent oracle lives in Python.
`timescale 1ns/1ps
module sb_envelope_tb;
    parameter integer CLOCK_HZ=50000000;
    localparam realtime HALF_NS=500000000.0/CLOCK_HZ;
    reg clk=0;always #(HALF_NS)clk=~clk;
    reg reset_n=0,enabled=1,a0=0;
    reg [1:0] write_strobe=0;
    reg [7:0] data=0;
    wire signed [15:0] chip0_left,chip0_right,chip1_left,chip1_right;
    wire clock_enable;
    integer cycles=0,ticks=0,trace,case_no=0;
    integer chip=0,group_no=0,shape=0,resolution=0,invert=0,external_clock=1;
    sb_cms_pair #(.CLOCK_HZ(CLOCK_HZ)) dut(.*);
    always @(posedge clk)begin cycles<=cycles+1;if(clock_enable)ticks<=ticks+1;end
    function automatic integer envelope_left;
        if(chip==0)begin
            if(group_no==0)return int'(dut.chip0.top.amp2.env_l);
            return int'(dut.chip0.bottom.amp2.env_l);
        end
        if(group_no==0)return int'(dut.chip1.top.amp2.env_l);
        return int'(dut.chip1.bottom.amp2.env_l);
    endfunction
    function automatic integer envelope_right;
        if(chip==0)begin
            if(group_no==0)return int'(dut.chip0.top.amp2.env_r);
            return int'(dut.chip0.bottom.amp2.env_r);
        end
        if(group_no==0)return int'(dut.chip1.top.amp2.env_r);
        return int'(dut.chip1.bottom.amp2.env_r);
    endfunction
    function automatic bit internal_pulse;
        if(chip==0)begin
            if(group_no==0)return dut.chip0.top.pulse_envelope;
            return dut.chip0.bottom.pulse_envelope;
        end
        if(group_no==0)return dut.chip1.top.pulse_envelope;
        return dut.chip1.bottom.pulse_envelope;
    endfunction
    task automatic step(input integer n);repeat(n)begin @(posedge clk);#1;end endtask
    task automatic write_byte(input bit address_bit,input byte value);
        @(negedge clk);a0=address_bit;data=value;write_strobe=2'(1<<chip);
        step(1);@(negedge clk);write_strobe=0;step(3);
    endtask
    task automatic reg_write(input integer regno,input byte value);
        write_byte(1,8'(regno));write_byte(0,value);
    endtask
    task automatic record(input integer index);
        $fdisplay(trace,"%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d",
            case_no,chip,group_no,shape,resolution,invert,external_clock,index,ticks,
            envelope_left(),envelope_right(),chip==0?int'(chip0_left):int'(chip1_left),
            chip==0?int'(chip0_right):int'(chip1_right),cycles,
            chip==0?int'(chip1_left):int'(chip0_left),chip==0?int'(chip1_right):int'(chip0_right));
    endtask
    initial begin:suite
        integer control,previous_tick,pulse_tick,limit;
        bit old_pulse;
        trace=$fopen("trace.csv","w");
        $fdisplay(trace,"case,chip,group,shape,resolution,invert,external,step,ticks,left,right,pcm_left,pcm_right,cycle,other_left,other_right");
        for(chip=0;chip<2;chip++)for(group_no=0;group_no<2;group_no++)
        for(external_clock=0;external_clock<2;external_clock++)
        for(shape=0;shape<8;shape++)for(resolution=0;resolution<2;resolution++)for(invert=0;invert<2;invert++)begin
            @(negedge clk);reset_n=0;step(6);reset_n=1;step(10);
            reg_write(group_no==0?2:5,8'hff);
            // Internal envelope clock is tone generator 1 or 4, regardless of FE.
            reg_write(group_no==0?9:12,8'hff);
            reg_write(group_no==0?16:18,group_no==0?8'h70:8'h07);
            control=external_clock*32+resolution*16+shape*2+invert;
            reg_write(24+group_no,8'(control));step(8);
            reg_write(28,3);step(20);reg_write(28,1);
            reg_write(24+group_no,8'(control+128));step(20);
            previous_tick=-1;old_pulse=internal_pulse();
            for(integer index=0;index<128;index++)begin
                if(external_clock!=0)begin
                    // Writes of the envelope address are its external clock.
                    write_byte(1,8'(24+group_no));step(20);record(index+1);
                end else begin
                    limit=CLOCK_HZ/100;
                    do begin step(1);limit--;end while(!internal_pulse() && limit>0);
                    if(limit==0)$fatal(1,"internal envelope clock timeout");
                    pulse_tick=ticks;
                    if(previous_tick>=0 && pulse_tick-previous_tick!=512)$fatal(1,"internal envelope clock divider");
                    previous_tick=pulse_tick;
                    // One edge consumes the pulse; allow the output mixer to settle.
                    step(20);record(index+1);
                end
            end
            case_no++;
        end
        $fclose(trace);$display("PASS ENVELOPE TRACE clock=%0d cases=%0d steps=128",CLOCK_HZ,case_no);$finish;
    end
    initial begin #4000000000;$fatal(1,"envelope suite timeout");end
endmodule
