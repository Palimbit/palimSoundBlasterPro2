// SPDX-License-Identifier: GPL-3.0-or-later
`timescale 1ns/1ps
// Deterministic held electrical steps; no firmware or native sound engines.
module sb_audio_transients_tb;
    parameter integer CLOCK_HZ=50000000,GRID_HZ=384000,PCM_HZ=48000;
    reg clk=0;always #(500000000.0/CLOCK_HZ)clk=~clk;
    reg reset_n=0,enabled=0,mute=1;reg [7:0] dac_code=0;
    reg signed [31:0] opl_volts=0,cms_left_volts=0,cms_right_volts=0;
    reg [1:0] volume_setting=3;
    wire valid,pcm_clipped,fault,intermediate_clip;
    wire signed [15:0] pcm_left,pcm_right;wire [31:0] pcm_frame,pcm_source_tag;
    sb_audio_chain #(.CLOCK_HZ(CLOCK_HZ),.GRID_HZ(GRID_HZ),.PCM_HZ(PCM_HZ)) dut(.*);
    wire narrow_valid,narrow_clip;wire signed [15:0] narrow_l,narrow_r;
    sb_audio_normalize #(.FS_POW(0)) narrow(.clk(clk),.reset_n(reset_n),.enabled(enabled),.sample_enable(dut.fir_valid),
        .left_volts(dut.fir_l),.right_volts(dut.fir_r),.ready(),.valid(narrow_valid),.clip_left(),.clip_right(),.clipped(narrow_clip),.left(narrow_l),.right(narrow_r));
    integer cycle=0,mode=0,limit_frames=2048,stage=0,events,sums,fine,pcm,marks,old_code=-1,old_mute=-1,old_opl=0,old_left=0,old_right=0,old_setting=-1;
    integer busy_changes=0;
    reg [83:0] peak_front=0,peak_common=0,peak_fir=0;
    function automatic [83:0] magnitude(input signed [83:0] x);return x<0?-x:x;endfunction
    always @(posedge clk)begin
        if(enabled && reset_n)begin
            cycle++;
            if(dut.dsp.busy && dut.dsp.slot<10 && magnitude(dut.dsp.total)>peak_front)peak_front=magnitude(dut.dsp.total);
            if(dut.opl.busy && dut.opl.slot<5 && magnitude(dut.opl.total)>peak_front)peak_front=magnitude(dut.opl.total);
            if(dut.cms.busy && dut.cms.slot<10)begin
                if(magnitude(dut.cms.total_l)>peak_front)peak_front=magnitude(dut.cms.total_l);
                if(magnitude(dut.cms.total_r)>peak_front)peak_front=magnitude(dut.cms.total_r);
            end
            if(dut.output_network.busy && dut.output_network.part<3)begin
                if(magnitude(dut.output_network.total_l)>peak_common)peak_common=magnitude(dut.output_network.total_l);
                if(magnitude(dut.output_network.total_r)>peak_common)peak_common=magnitude(dut.output_network.total_r);
            end
            if(dut.fir.busy && dut.fir.pipe_valid)begin
                if(magnitude(dut.fir.total_left)>peak_fir)peak_fir=magnitude(dut.fir.total_left);
                if(magnitude(dut.fir.total_right)>peak_fir)peak_fir=magnitude(dut.fir.total_right);
            end
            if(integer'(dac_code)!=old_code || integer'(mute)!=old_mute || opl_volts!=old_opl || cms_left_volts!=old_left || cms_right_volts!=old_right || integer'(volume_setting)!=old_setting)begin
                $fwrite(events,"%0d,%0d,%0d,%0d,%0d,%0d,%0d\n",cycle,dac_code,mute,$signed(opl_volts),$signed(cms_left_volts),$signed(cms_right_volts),volume_setting);
                old_code=integer'(dac_code);old_mute=integer'(mute);old_opl=opl_volts;old_left=cms_left_volts;old_right=cms_right_volts;old_setting=integer'(volume_setting);
            end
        end
        #1;
        if(enabled && reset_n)begin
            if(fault || intermediate_clip || pcm_clipped)$fatal(1,"transient unexpected fault, intermediate clip or default PCM clip");
            if(dut.sum_valid)$fwrite(sums,"%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d\n",dut.sum_tag,cycle,$signed(dut.dsp_value),$signed(dut.opl_value),$signed(dut.cms_l),$signed(dut.cms_r),$signed(dut.sum_l),$signed(dut.sum_r));
            if(dut.out_valid)$fwrite(fine,"%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d\n",dut.out_tag,cycle,dut.output_network.setting,$signed(dut.out_l),$signed(dut.out_r),$signed(dut.output_network.state_l[0]),$signed(dut.output_network.state_l[1]),$signed(dut.output_network.state_l[2]),$signed(dut.output_network.state_r[0]),$signed(dut.output_network.state_r[1]),$signed(dut.output_network.state_r[2]));
            if(valid)begin
                if(!narrow_valid || pcm_source_tag!=(pcm_frame+1)*(1536000/PCM_HZ)-1)$fatal(1,"transient export timing");
                $fwrite(pcm,"%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d\n",pcm_frame,pcm_source_tag,$signed(dut.fir_l),$signed(dut.fir_r),$signed(pcm_left),$signed(pcm_right),$signed(narrow_l),$signed(narrow_r),narrow_clip,cycle);
                if(pcm_frame==limit_frames-1)begin
                    if(mode==0 && busy_changes!=4)$fatal(1,"four volume changes during active calculation");
                    $fclose(events);$fclose(sums);$fclose(fine);$fclose(pcm);$fclose(marks);
                    $display("MAC PEAK front=%0d common=%0d fir=%0d",peak_front,peak_common,peak_fir);
                    $display("PASS TRANSIENT clock=%0d grid=%0d pcm=%0d mode=%0d frames=%0d busy_volume_changes=%0d",CLOCK_HZ,GRID_HZ,PCM_HZ,mode,limit_frames,busy_changes);$finish;
                end
            end
        end
    end
    task automatic wait_cycle(input integer target);
        while(cycle<target)begin @(posedge clk);#2;end
    endtask
    task automatic mark(input integer id,input integer ms,input bit need_busy);
        wait_cycle(integer'((64'(CLOCK_HZ)*ms)/1000)+11);
        if(need_busy)while(!dut.output_network.busy)begin @(posedge clk);#2;end
        @(negedge clk);stage=id;
        if(need_busy)begin if(!dut.output_network.busy)$fatal(1,"volume changed while job active");busy_changes++;end
        $fwrite(marks,"%0d,%0d,%0d\n",stage,cycle+1,dut.output_network.busy);
    endtask
    initial begin
        if(!$value$plusargs("MODE=%d",mode))mode=0;
        limit_frames=(mode==0?65536:16384)/(1536000/PCM_HZ);
        events=$fopen("events.csv","w");sums=$fopen("sums.csv","w");fine=$fopen("fine.csv","w");pcm=$fopen("pcm.csv","w");marks=$fopen("markers.csv","w");
        if(events==0 || sums==0 || fine==0 || pcm==0 || marks==0)$fatal(1,"transient trace files");
        $fwrite(events,"cycle,code,mute,opl,cms_l,cms_r,setting\n");$fwrite(sums,"tag,cycle,dsp,opl,cms_l,cms_r,left,right\n");
        $fwrite(fine,"tag,cycle,setting,left,right,l0,l1,l2,r0,r1,r2\n");$fwrite(pcm,"frame,tag,fir_l,fir_r,pcm_l,pcm_r,narrow_l,narrow_r,narrow_clip,cycle\n");$fwrite(marks,"stage,cycle,busy\n");
        repeat(4)@(posedge clk);#2;reset_n=1;enabled=1;
        if(mode==0)begin
            mark(1,2,0);dac_code=255;mute=0;
            mark(2,6,0);dac_code=0;
            mark(3,8,0);dac_code=255;
            mark(4,10,0);mute=1;dac_code=64;
            mark(5,12,0);dac_code=192;
            mark(6,14,0);mute=0;
            mark(7,16,0);opl_volts=32'sd268435456;cms_left_volts=-32'sd536870912;cms_right_volts=-32'sd268435456;
            mark(8,18,1);volume_setting=2;
            mark(9,20,1);volume_setting=1;
            mark(10,22,1);volume_setting=0;
            mark(11,26,1);volume_setting=3;
            mark(12,30,0);dac_code=0;mute=1;opl_volts=0;cms_left_volts=0;cms_right_volts=0;
        end else begin
            mark(1,1,0);dac_code=255;mute=0;opl_volts=32'sd1879048192;
            mark(2,2,0);dac_code=0;opl_volts=-32'sd1879048192;cms_left_volts=-32'sd536870912;cms_right_volts=-32'sd536870912;
            mark(3,3,0);dac_code=0;mute=1;opl_volts=0;cms_left_volts=0;cms_right_volts=0;
        end
    end
    initial begin #100000000;$fatal(1,"transient timeout");end
endmodule
