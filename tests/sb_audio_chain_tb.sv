// SPDX-License-Identifier: GPL-3.0-or-later
// Local MCU firmware simulation, read-only OPL/CMS and ideal event-driven DAC branch.
`timescale 1ns/1ps
module sb_audio_chain_tb;
    parameter integer CLOCK_HZ=50000000,OUTPUT_HZ=384000,PCM_HZ=48000;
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
    reg [15:0] host_address=0;reg host_read=0,host_write=0;reg [7:0] host_data=0,rom_data=0,dma_data=0;
    reg dma_ack=0;wire [7:0] host_result,dac_code;wire [15:0] rom_address;
    wire dma_req,irq,mailbox_error,oscillator_enable;reg [7:0] program_rom[0:4095];integer minor=2;
    sb_card_mcu #(.CLOCK_HZ(CLOCK_HZ)) mcu(.clk(clk),.reset_n(reset_n),.enabled(1'b1),.io_base(16'h220),
        .io_addr(host_address),.io_read(host_read),.io_write(host_write),.io_wdata(host_data),.io_selected(),.io_rdata(host_result),
        .dma_req(dma_req),.dma_ack(dma_ack),.dma_data(dma_data),.dma_from_device(1'b0),.dma_rdata(),.irq(irq),
        .pcm(),.pcm_valid(),.mailbox_overrun(mailbox_error),.adc_sample(8'd128),.midi_rx(1'b1),.midi_tx(),
        .rom_addr(rom_address),.rom_data(rom_data),.dac_raw(dac_code),.oscillator_enable(oscillator_enable));
    wire dsp_mute=mcu.p2[0]; // Physical mute signal observed locally, no public PCM reconstruction.
    always @(posedge clk)if(oscillator_enable)rom_data<=rom_address<4096?program_rom[rom_address[11:0]]:8'hff;
    reg [1:0] volume_setting=3;
    wire pcm_out_valid,pcm_clip,chain_fault,intermediate_clip;wire signed [15:0] pcm_l,pcm_r;wire [31:0] pcm_frame,pcm_tag;
    sb_audio_chain #(.CLOCK_HZ(CLOCK_HZ),.GRID_HZ(OUTPUT_HZ),.PCM_HZ(PCM_HZ)) chain(
        .clk(clk),.reset_n(reset_n),.enabled(run),.dac_code(dac_code),.mute(dsp_mute),.opl_volts(opl_source),
        .cms_left_volts(cms_l),.cms_right_volts(cms_r),.volume_setting(volume_setting),.valid(pcm_out_valid),.pcm_clipped(pcm_clip),
        .fault(chain_fault),.intermediate_clip(intermediate_clip),.pcm_left(pcm_l),.pcm_right(pcm_r),.pcm_frame(pcm_frame),.pcm_source_tag(pcm_tag));
    integer cycle=0,frames=0,pcm_count=0,stage=0,last_native=-1;
    integer events,jobs,trace,markers,native,dma_trace,fine_trace,coarse_trace,fir_trace;
    reg signed [31:0] old_o,old_l,old_r;reg [7:0] old_code;reg old_mute;reg dsp_committing;
    always @(posedge clk)if(run)begin
        cycle++;
        if(cycle==1 || opl_source!=old_o || cms_l!=old_l || cms_r!=old_r || dac_code!=old_code || dsp_mute!=old_mute)
            $fdisplay(events,"%0d,%0d,%0d,%0d,%0d,%0d,%0d",cycle,$signed(pcm),$signed(opl_source),$signed(cms_l),$signed(cms_r),dac_code,dsp_mute);
        old_o=opl_source;old_l=cms_l;old_r=cms_r;old_code=dac_code;old_mute=dsp_mute;
        dsp_committing=chain.dsp.busy && chain.dsp.slot==10;
        if(pcm_valid)begin $fdisplay(native,"%0d",cycle);last_native=cycle;end
        #1;
        if(chain_fault || intermediate_clip || rsp_error || next_valid || mailbox_error)$fatal(1,"audio chain capacity and nominal range");
        if(dsp_committing)$fdisplay(jobs,"%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d",cycle,chain.dsp.duration,$signed(chain.dsp.held)/2912711,chain.dsp.held_mute,chain.dsp.publish,chain.dsp.held_tag,$signed(chain.dsp.state[0]),$signed(chain.dsp.state[1]),$signed(chain.dsp.state[2]));
        if(chain.sum_valid)$fdisplay(trace,"%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d",chain.sum_tag,cycle,$signed(chain.dsp_value),$signed(chain.opl_value),$signed(chain.cms_l),$signed(chain.cms_r),$signed(chain.sum_l),$signed(chain.sum_r));
        if(chain.out_valid)$fdisplay(fine_trace,"%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d",chain.out_tag,cycle,chain.output_network.setting,$signed(chain.out_l),$signed(chain.out_r),$signed(chain.output_network.state_l[0]),$signed(chain.output_network.state_l[1]),$signed(chain.output_network.state_l[2]),$signed(chain.output_network.state_r[0]),$signed(chain.output_network.state_r[1]),$signed(chain.output_network.state_r[2]));
        if(chain.coarse_valid)begin $fdisplay(coarse_trace,"%0d,%0d,%0d,%0d",chain.out_tag,cycle,$signed(chain.out_l),$signed(chain.out_r));frames++;end
        if(chain.fir_valid)$fdisplay(fir_trace,"%0d,%0d,%0d,%0d",chain.export_end_tag,cycle,$signed(chain.fir_l),$signed(chain.fir_r));
        if(pcm_out_valid)begin
            if(pcm_frame!=pcm_count)$fatal(1,"PCM sequence");
            $fdisplay(pcm_trace,"%0d,%0d,%0d,%0d,%0d,%0d",pcm_frame,pcm_tag,cycle,$signed(pcm_l),$signed(pcm_r),pcm_clip);pcm_count++;
        end
    end
    integer pcm_trace;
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
    task automatic host_wr(input integer off,input byte value);
        @(negedge clk);host_address=16'h220+16'(off);host_data=value;host_write=1;step(1);@(negedge clk);host_write=0;step(1);
    endtask
    task automatic host_rd(input integer off,output byte value);
        @(negedge clk);host_address=16'h220+16'(off);host_read=1;#1;value=host_result;step(1);@(negedge clk);host_read=0;step(1);
    endtask
    task automatic send(input byte value);
        byte status;integer limit;limit=CLOCK_HZ/100;
        do begin host_rd(12,status);limit--;end while(status[7] && limit>0);
        if(status[7])$fatal(1,"native DSP command timeout");host_wr(12,value);
    endtask
    task automatic receive(input byte expected);
        byte status,value;integer limit;limit=CLOCK_HZ/100;
        do begin host_rd(14,status);limit--;end while(!status[7] && limit>0);
        if(!status[7])$fatal(1,"native DSP reply timeout");host_rd(10,value);if(value!=expected)$fatal(1,"native firmware identity reply");
    endtask
    task automatic boot;
        host_wr(6,1);step(CLOCK_HZ/250000);host_wr(6,0);receive(8'haa);
    endtask
    task automatic direct(input byte value);
        integer limit;send(8'h10);send(value);limit=CLOCK_HZ/100;
        while(dac_code!=value && limit>0)begin step(1);limit--;end
        if(dac_code!=value)$fatal(1,"native raw DAC direct output");
    endtask
    task automatic speaker(input bit onoff);
        integer limit;send(onoff?8'hd1:8'hd3);limit=CLOCK_HZ/100;
        while(dsp_mute==onoff && limit>0)begin step(1);limit--;end
        if(dsp_mute==onoff)$fatal(1,"native physical mute command");
    endtask
    task automatic block_dma;
        integer limit;byte ignored;
        send(8'h40);send(8'd224);send(8'h14);send(8'd127);send(0);
        for(integer k=0;k<128;k++)begin
            limit=CLOCK_HZ/100;while(!dma_req && limit>0)begin step(1);limit--;end
            if(!dma_req)$fatal(1,"native PCM DMA request");
            @(negedge clk);dma_data=8'(k*73+19);dma_ack=1;step(1);@(negedge clk);dma_ack=0;
            limit=CLOCK_HZ/100;while(dac_code!=dma_data && limit>0)begin step(1);limit--;end
            if(dac_code!=dma_data)$fatal(1,"native DMA byte reaches physical DAC");
            $fdisplay(dma_trace,"%0d,%0d,%0d",k,cycle,dac_code);
        end
        limit=CLOCK_HZ/100;while(!irq && limit>0)begin step(1);limit--;end
        if(!irq)$fatal(1,"native PCM DMA completion");host_rd(14,ignored);
    endtask
    initial begin
        if($value$plusargs("MINOR=%d",minor))begin end
        $readmemh("program.mem",program_rom);
        events=$fopen("events.csv","w");trace=$fopen("sum.csv","w");markers=$fopen("markers.csv","w");native=$fopen("native.csv","w");jobs=$fopen("jobs.csv","w");dma_trace=$fopen("dma.csv","w");fine_trace=$fopen("fine.csv","w");coarse_trace=$fopen("coarse.csv","w");fir_trace=$fopen("fir.csv","w");pcm_trace=$fopen("pcm.csv","w");
        $fdisplay(events,"cycle,pcm,opl,cms_l,cms_r,code,mute");$fdisplay(trace,"tag,cycle,dsp,opl,cms_l,cms_r,left,right");
        $fdisplay(markers,"stage,cycle,frame");$fdisplay(native,"cycle");$fdisplay(jobs,"cycle,duration,code,mute,publish,tag,s0,s1,s2");$fdisplay(dma_trace,"index,cycle,code");
        $fdisplay(fine_trace,"tag,cycle,setting,left,right,l0,l1,l2,r0,r1,r2");$fdisplay(coarse_trace,"tag,cycle,left,right");$fdisplay(fir_trace,"tag,cycle,left,right");$fdisplay(pcm_trace,"frame,tag,cycle,left,right,clipped");
        step(6);@(negedge clk);reset_n=1;step(300);boot();send(8'he1);receive(2);receive(8'(minor));speaker(1);direct(128);
        fm(1,8'h20);fm(8,0);fm('h20,1);fm('h23,1);fm('h40,'h3f);fm('h43,0);fm('h60,'hf0);fm('h63,'hf0);
        fm('h80,'h77);fm('h83,'h77);fm('hc0,1);fm('ha0,'h44);fm('hb0,'h32);
        for(integer chip=0;chip<2;chip++)begin cms_reg(chip,0,chip==0?8'h0f:8'hf0);cms_reg(chip,8,8'(255-37*chip));cms_reg(chip,16,7);cms_reg(chip,20,1);cms_reg(chip,28,1);end
        step(CLOCK_HZ/100);@(negedge clk);run=1;$fdisplay(markers,"0,1,0");
        until_frame(1024);mark(1);volume_setting=2;direct(0);direct(255);direct(1);direct(254);direct(127);direct(128);direct(32);direct(224);
        until_frame(2048);mark(2);volume_setting=1;block_dma();until_frame(4096);mark(3);volume_setting=0;speaker(0);
        until_frame(frames+256);mark(4);volume_setting=3;direct(255);until_frame(frames+256);mark(5);volume_setting=2;speaker(1);
        until_frame(frames+256);mark(6);volume_setting=1;boot();until_frame(frames+128);mark(7);volume_setting=3;speaker(1);direct(64);until_frame(16384);
        while(pcm_count<16384/(OUTPUT_HZ/PCM_HZ))step(1);
        if(pcm_count!=16384/(OUTPUT_HZ/PCM_HZ))$fatal(1,"PCM coverage count");
        @(negedge clk);run=0;step(3);
        if(pcm_out_valid || chain_fault || pcm_l!=0 || pcm_r!=0 || intermediate_clip)$fatal(1,"chain disable clears pending output");
        $fclose(events);$fclose(trace);$fclose(markers);$fclose(native);$fclose(jobs);$fclose(dma_trace);$fclose(fine_trace);$fclose(coarse_trace);$fclose(fir_trace);$fclose(pcm_trace);
        $display("PASS AUDIO CHAIN clock=%0d grid=%0d pcm_hz=%0d minor=%0d coarse=%0d pcm=%0d",CLOCK_HZ,OUTPUT_HZ,PCM_HZ,minor,frames,pcm_count);$finish;
    end
    initial begin #250000000;$fatal(1,"audio chain timeout");end
endmodule
