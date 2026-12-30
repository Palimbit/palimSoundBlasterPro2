// SPDX-License-Identifier: GPL-3.0-or-later
// Read-only external OPL, pinned CMS and own branches. DSP is a tagged TEST
// contribution already in mix units; no DSP firmware or DAC path is emulated here.
`timescale 1ns/1ps
module sb_opl_alignment_tb;
    parameter integer CLOCK_HZ=50000000,OUTPUT_HZ=384000,BAD_TAG=0;
    reg clk=0;always #(500000000.0/CLOCK_HZ)clk=~clk;
    reg reset_n=0,run=0;reg [1:0] volume=0;
    reg req_valid=0;reg [19:0] req_addr=0;reg [7:0] req_data=0;
    wire req_ready,rsp_valid,rsp_error,next_valid,pcm_valid;wire [7:0] rsp_data;wire signed [15:0] pcm;
    cpu_pcs86_adlib_byte #(.CLOCK_HZ(CLOCK_HZ)) opl(.clk(clk),.reset_n(reset_n),.enabled(1'b1),.volume(volume),
        .req_valid(req_valid),.req_io(1'b1),.req_write(1'b1),.req_inta(1'b0),.req_addr(req_addr),.req_data(req_data),
        .req_ready(req_ready),.rsp_valid(rsp_valid),.rsp_error(rsp_error),.rsp_data(rsp_data),
        .next_valid(next_valid),.next_ready(1'b1),.next_rsp(1'b0),.next_error(1'b0),.next_data(8'hff),.pcm(pcm),.pcm_valid(pcm_valid));
    reg [1:0] cms_write=0;reg cms_a0=0;reg [7:0] cms_data=0;
    wire signed [15:0] c0l,c0r,c1l,c1r;wire ce;
    sb_cms_pair #(.CLOCK_HZ(CLOCK_HZ)) cms(.clk(clk),.reset_n(reset_n),.enabled(1'b1),.write_strobe(cms_write),.a0(cms_a0),.data(cms_data),
        .chip0_left(c0l),.chip0_right(c0r),.chip1_left(c1l),.chip1_right(c1r),.clock_enable(ce));
    wire signed [31:0] opl_source=$signed(pcm)*32'sd8192;
    function automatic signed [31:0] cms_scale(input integer a,input integer b);
        return -int'(((64'(a)+64'(b))*64'sd268435456+8160)/16320);
    endfunction
    wire signed [31:0] cms_l=cms_scale(c0l,c1l),cms_r=cms_scale(c0r,c1r);
    wire signed [31:0] ov,cl,cr;wire ov_valid,cv_valid,oe,ce_error,oc,cc;
    sb_opl_prefilter #(.CLOCK_HZ(CLOCK_HZ),.OUTPUT_HZ(OUTPUT_HZ)) opf(.clk(clk),.reset_n(reset_n),.enabled(run),
        .source_volts(opl_source),.mixed_volts(ov),.valid(ov_valid),.overrun(oe),.clipped(oc));
    sb_cms_prefilter #(.CLOCK_HZ(CLOCK_HZ),.OUTPUT_HZ(OUTPUT_HZ)) cpf(.clk(clk),.reset_n(reset_n),.enabled(run),
        .source_left(cms_l),.source_right(cms_r),.left(cl),.right(cr),.valid(cv_valid),.overrun(ce_error),.clipped(cc));
    reg dsp_valid=0;reg [31:0] dsp_tag=0,opl_tag=0,cms_tag=0;reg signed [31:0] dsp_value=0;
    wire dr,orr;
    wire csr,sum_valid,sum_error,sum_clipped;wire [31:0] sum_tag;wire signed [31:0] sum_l,sum_r;
    sb_audio_frame_sum sum(.clk(clk),.reset_n(reset_n),.enabled(run),.dsp_valid(dsp_valid),.opl_valid(ov_valid),.cms_valid(cv_valid),
        .dsp_tag(dsp_tag),.opl_tag(opl_tag),.cms_tag(cms_tag),.dsp_left(dsp_value),.dsp_right(dsp_value),
        .opl_left(ov),.opl_right(ov),.cms_left(cl),.cms_right(cr),.dsp_ready(dr),.opl_ready(orr),.cms_ready(csr),
        .valid(sum_valid),.protocol_error(sum_error),.clipped(sum_clipped),.frame_tag(sum_tag),.left(sum_l),.right(sum_r));
    integer cycle=0,frames=0,branches=0,fast_index=0,dsp_index=0,stage=0,last_native=-1;
    integer events,fast,trace,branch_trace,markers,native;
    reg signed [31:0] old_o,old_l,old_r;reg committing;
    function automatic signed [31:0] dsp_test(input integer tag);return (tag%64-32)*262144;endfunction
    always @(negedge clk)begin
        dsp_valid=0;
        if(run && cycle+1==((64'(dsp_index)+1)*CLOCK_HZ+OUTPUT_HZ-1)/OUTPUT_HZ+42+dsp_index%13)begin
            dsp_valid=1;dsp_tag=dsp_index+(BAD_TAG && dsp_index==31?1:0);dsp_value=dsp_test(dsp_index);dsp_index++;
        end
    end
    always @(posedge clk)begin
        if(!run)begin opl_tag<=0;cms_tag<=0;end
        else begin
            cycle++;
            if(ov_valid)begin if(!orr)$fatal(1,"OPL collector admission");opl_tag<=opl_tag+1'b1;end
            if(cv_valid)begin if(!csr)$fatal(1,"CMS collector admission");cms_tag<=cms_tag+1'b1;end
            if(dsp_valid && !dr)$fatal(1,"DSP test collector admission");
            if(cycle==1 || opl_source!=old_o || cms_l!=old_l || cms_r!=old_r)
                $fdisplay(events,"%0d,%0d,%0d,%0d,%0d",cycle,$signed(pcm),$signed(opl_source),$signed(cms_l),$signed(cms_r));
            old_o=opl_source;old_l=cms_l;old_r=cms_r;
            if(pcm_valid)begin
                if(last_native>=0 && cycle-last_native!=(72*64'(CLOCK_HZ))/3579545 && cycle-last_native!=(72*64'(CLOCK_HZ))/3579545+1)$fatal(1,"native OPL cadence");
                last_native=cycle;$fdisplay(native,"%0d",cycle);
            end
            committing=opf.busy && opf.slot==5;
            #1;
            if(oe || ce_error || oc || cc || rsp_error || next_valid)$fatal(1,"aligned audio nominal range and source errors");
            if(sum_error)$fatal(1,"audio frame protocol");
            if(committing)begin
                if(cycle!=((64'(fast_index)+1)*CLOCK_HZ+1535999)/1536000+20)$fatal(1,"OPL fast state timing");
                $fdisplay(fast,"%0d,%0d,%0d,%0d,%0d",fast_index,opf.long_period?CLOCK_HZ/1536000+1:CLOCK_HZ/1536000,
                    $signed(opf.held),$signed(opf.state[0]),$signed(opf.state[1]));fast_index++;
            end
            if(ov_valid!==cv_valid)$fatal(1,"OPL and CMS publication phase");
            if(ov_valid)begin
                if(cycle!=((64'(branches)+1)*CLOCK_HZ+OUTPUT_HZ-1)/OUTPUT_HZ+25)$fatal(1,"branch common timestamp");
                $fdisplay(branch_trace,"%0d,%0d,%0d,%0d,%0d",branches,cycle,$signed(ov),$signed(cl),$signed(cr));branches++;
            end
            if(sum_valid)begin
                if(sum_tag!=frames || sum_clipped)$fatal(1,"sum sequence and nominal range");
                $fdisplay(trace,"%0d,%0d,%0d,%0d,%0d",sum_tag,cycle,$signed(left_value()),$signed(sum_l),$signed(sum_r));frames++;
            end
        end
    end
    function automatic signed [31:0] left_value();return dsp_test(frames);endfunction
    task automatic step(input integer n);repeat(n)begin @(posedge clk);#2;end endtask
    task automatic access(input integer address,input byte value);
        integer limit;limit=1024;@(negedge clk);req_addr=address;req_data=value;req_valid=1;
        while(!req_ready && limit>0)begin step(1);limit--;end
        if(limit==0)$fatal(1,"native OPL request timeout");step(1);@(negedge clk);req_valid=0;step(2);
    endtask
    task automatic fm(input byte address,input byte value);access('h388,address);access('h389,value);endtask
    task automatic cms_reg(input integer chip,input byte address,input byte value);
        @(negedge clk);cms_a0=1;cms_data=address;cms_write=2'(1<<chip);step(1);@(negedge clk);cms_write=0;step(3);
        @(negedge clk);cms_a0=0;cms_data=value;cms_write=2'(1<<chip);step(1);@(negedge clk);cms_write=0;step(3);
    endtask
    task automatic until_frame(input integer goal);while(frames<goal)step(1);endtask
    task automatic mark(input integer id);@(negedge clk);stage=id;$fdisplay(markers,"%0d,%0d,%0d",stage,cycle+1,frames);endtask
    initial begin
        events=$fopen("events.csv","w");fast=$fopen("fast.csv","w");trace=$fopen("sum.csv","w");branch_trace=$fopen("branches.csv","w");markers=$fopen("markers.csv","w");native=$fopen("native.csv","w");
        $fdisplay(events,"cycle,pcm,opl,cms_l,cms_r");$fdisplay(fast,"index,cycles,input,s0,s1");$fdisplay(trace,"tag,cycle,dsp,left,right");
        $fdisplay(branch_trace,"index,cycle,opl,cms_l,cms_r");$fdisplay(markers,"stage,cycle,frame");$fdisplay(native,"cycle");
        step(6);@(negedge clk);reset_n=1;step(300);
        fm(1,8'h20);fm(8,0);fm('h20,1);fm('h23,1);fm('h40,'h3f);fm('h43,0);fm('h60,'hf0);fm('h63,'hf0);
        fm('h80,'h77);fm('h83,'h77);fm('hc0,1);fm('ha0,'h44);fm('hb0,'h32);
        for(integer chip=0;chip<2;chip++)begin cms_reg(chip,0,chip==0?8'h0f:8'hf0);cms_reg(chip,8,8'(255-37*chip));cms_reg(chip,16,7);cms_reg(chip,20,1);cms_reg(chip,28,1);end
        step(CLOCK_HZ/100);@(negedge clk);run=1;$fdisplay(markers,"0,1,0");
        until_frame(4096);mark(1);fm('ha0,'h87);fm('hb0,'h35);cms_reg(0,22,1);cms_reg(0,21,1);until_frame(6144);
        mark(2);volume=1;until_frame(7168);mark(3);volume=2;until_frame(8192);
        mark(4);volume=3;until_frame(9216);mark(5);volume=0;until_frame(10240);
        mark(6);fm('hb0,'h15);until_frame(12288);mark(7);fm('hb0,'h35);until_frame(16384);
        @(negedge clk);run=0;step(3);
        if(sum_valid || sum_error || sum_l!=0 || sum_r!=0)$fatal(1,"audio epoch disable clears pending contributions");
        $fclose(events);$fclose(fast);$fclose(trace);$fclose(branch_trace);$fclose(markers);$fclose(native);
        $display("PASS OPL ALIGNMENT clock=%0d rate=%0d frames=%0d",CLOCK_HZ,OUTPUT_HZ,frames);$finish;
    end
    initial begin #250000000;$fatal(1,"OPL alignment timeout");end
endmodule
