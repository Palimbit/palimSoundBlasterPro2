// SPDX-License-Identifier: GPL-3.0-or-later
`timescale 1ns/1ps
module sb_audio_frame_sum_tb;
    reg clk=0;always #10 clk=~clk;
    reg reset_n=0,enabled=1,dsp_valid=0,opl_valid=0,cms_valid=0;
    reg [3:0] dsp_tag=0,opl_tag=0,cms_tag=0;
    reg signed [31:0] dsp_left=0,dsp_right=0,opl_left=0,opl_right=0,cms_left=0,cms_right=0;
    wire dsp_ready,opl_ready,cms_ready,valid,protocol_error,clipped;wire [3:0] frame_tag;wire signed [31:0] left,right;
    sb_audio_frame_sum #(.TAG_BITS(4)) dut(.*);
    integer trace,frames=0,faults=0;
    task automatic step(input integer n);repeat(n)begin @(posedge clk);#1;end endtask
    task automatic quiet;@(negedge clk);dsp_valid=0;opl_valid=0;cms_valid=0;endtask
    task automatic clear(input bit by_disable);
        quiet();if(by_disable)enabled=0;else reset_n=0;step(2);
        if(valid || protocol_error || clipped || left!=0 || right!=0 || frame_tag!=0)$fatal(1,"join reset disable clear");
        enabled=1;reset_n=1;
    endtask
    function automatic integer limit(input longint v);return v>2147483647?2147483647:v< -2147483648?-2147483648:int'(v);endfunction
    task automatic expect_frame(input integer tag,input longint l,input longint r);
        if(!valid || protocol_error || frame_tag!=4'(tag) || left!=limit(l) || right!=limit(r) || clipped!=(l>2147483647 || l< -2147483648 || r>2147483647 || r< -2147483648))$fatal(1,"tagged join arithmetic and clipping");
        $fdisplay(trace,"%0d,%0d,%0d,%0d,%0d,%0d",frames,tag,l,r,$signed(left),$signed(right));frames++;
    endtask
    task automatic fault_check;
        quiet();step(2);if(!protocol_error || valid || dsp_ready || opl_ready || cms_ready)$fatal(1,"join protocol fault sticks and blocks admission");faults++;
    endtask
    initial begin:suite
        reg [31:0] rng;integer a,b,c,d,e,f,waited;
        trace=$fopen("trace.csv","w");$fdisplay(trace,"frame,tag,sum_l,sum_r,left,right");clear(0);rng=32'habc12345;
        for(integer k=0;k<4096;k++)begin
            rng=rng^(rng<<13);rng=rng^(rng>>17);rng=rng^(rng<<5);a=$signed(rng);b=~a;
            rng=rng^(rng<<13);rng=rng^(rng>>17);rng=rng^(rng<<5);c=$signed(rng);d=~c;
            rng=rng^(rng<<13);rng=rng^(rng>>17);rng=rng^(rng<<5);e=$signed(rng);f=~e;
            // Rotate arrival order and introduce unequal gaps.
            for(integer j=0;j<3;j++)begin
                quiet();step(j%2);@(negedge clk);
                case((j+k)%3)
                    0:begin if(!dsp_ready)$fatal(1,"DSP ready for empty slot");dsp_valid=1;dsp_tag=4'(k);dsp_left=a;dsp_right=b;end
                    1:begin if(!opl_ready)$fatal(1,"OPL ready for empty slot");opl_valid=1;opl_tag=4'(k);opl_left=c;opl_right=d;end
                    2:begin if(!cms_ready)$fatal(1,"CMS ready for empty slot");cms_valid=1;cms_tag=4'(k);cms_left=e;cms_right=f;end
                endcase
                step(1);
            end
            quiet();waited=0;while(!valid && waited<3)begin step(1);waited++;end
            expect_frame(k,64'(a)+64'(c)+64'(e),64'(b)+64'(d)+64'(f));step(1);
            if(valid)$fatal(1,"join valid is a pulse");
        end
        clear(0);
        // One new frame each edge, including take-and-refill and 4-bit wrap.
        for(integer k=0;k<257;k++)begin
            @(negedge clk);dsp_valid=k<256;opl_valid=k<256;cms_valid=k<256;
            dsp_tag=4'(k);opl_tag=4'(k);cms_tag=4'(k);
            dsp_left=k;opl_left=2*k;cms_left=3*k;dsp_right=-k;opl_right=-2*k;cms_right=-3*k;
            if(k<256 && (!dsp_ready || !opl_ready || !cms_ready))$fatal(1,"join one-frame-per-clock readiness");
            step(1);if(k>0)expect_frame(k-1,6*(k-1),-6*(k-1));
        end
        quiet();step(1);if(valid)$fatal(1,"stream drain count");
        // Wrong tags, including a common future tag and duplicate old tags.
        for(integer testno=0;testno<3;testno++)begin
            clear(testno[0]);@(negedge clk);dsp_valid=1;opl_valid=1;cms_valid=1;
            dsp_tag=0;opl_tag=testno==0?1:0;cms_tag=0;
            if(testno==1)begin dsp_tag=1;opl_tag=1;cms_tag=1;end
            step(1);quiet();step(1);
            if(testno==2)begin
                expect_frame(0,0,0); // inputs are explicitly cleared below before this test
                @(negedge clk);dsp_valid=1;opl_valid=1;cms_valid=1;step(1);quiet();step(1);
            end
            fault_check();
            dsp_left=0;opl_left=0;cms_left=0;dsp_right=0;opl_right=0;cms_right=0;
        end
        clear(0);@(negedge clk);dsp_valid=1;dsp_tag=0;step(1);step(1);fault_check();
        clear(1);quiet();step(2);
        if(frames!=4353 || faults!=4)$fatal(1,"join coverage count");
        $fclose(trace);$display("PASS FRAME JOIN frames=%0d protocol_faults=%0d",frames,faults);$finish;
    end
    initial begin #10000000;$fatal(1,"join timeout");end
endmodule
