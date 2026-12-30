// SPDX-License-Identifier: GPL-3.0-or-later
// Local authorized firmware simulation, no firmware bytes in this source.
`timescale 1ns/1ps
module sb_adc_dynamic_tb;
    `include "jt8051_param.vh"
    parameter integer CLOCK_HZ=50000000;
    reg clk=0;always #(500000000.0/CLOCK_HZ)clk=~clk;
    reg reset_n=0;reg [1:0] requested_profile=0;wire [1:0] active_profile;
    reg [15:0] io_base=16'h220;reg aen=0,ior_n=1,iow_n=1,dack_n=1;
    reg [19:0] address=0;reg [7:0] write_data=0,adc_sample=0,rom_data=0;
    wire [7:0] bus_data,dac_raw;wire bus_drive,io_selected,dma_req,irq,mailbox_overrun,rom_bank,oscillator_enable;
    wire [15:0] rom_addr;wire midi_tx;wire opl_read,opl_write,opl_a0,cms_a0;wire [1:0] cms_write;wire [7:0] sound_wdata;
    wire signed [15:0] audio_left,audio_right;wire audio_valid,audio_clipped,legacy_unsupported,legacy_underrun;
    sb_card_isa #(.CLOCK_HZ(CLOCK_HZ),.INTERNAL_CMS(0)) dut(.clk(clk),.reset_n(reset_n),.requested_profile(requested_profile),.active_profile(active_profile),
        .io_base(io_base),.aen(aen),.ior_n(ior_n),.iow_n(iow_n),.dack_n(dack_n),.address(address),.write_data(write_data),.bus_data(bus_data),.bus_drive(bus_drive),.io_selected(io_selected),
        .dma_req(dma_req),.irq(irq),.adc_sample(adc_sample),.midi_rx(1'b1),.midi_tx(midi_tx),.dac_raw(dac_raw),.mailbox_overrun(mailbox_overrun),.rom_addr(rom_addr),.rom_bank(rom_bank),.oscillator_enable(oscillator_enable),.rom_data(rom_data),
        .cms_enabled(1'b0),.gameport_enabled(1'b0),.buttons_n(4'hf),.axis_connected(4'd0),.axis_ticks(96'd0),.opl_read(opl_read),.opl_write(opl_write),.opl_a0(opl_a0),.cms_write(cms_write),.cms_a0(cms_a0),.sound_wdata(sound_wdata),
        .opl_rdata(8'hff),.sample_enable(1'b0),.opl_pcm(16'sd0),.cms0_left(16'sd0),.cms0_right(16'sd0),.cms1_left(16'sd0),.cms1_right(16'sd0),.aux_pcm(16'sd0),.audio_left(audio_left),.audio_right(audio_right),.audio_valid(audio_valid),.audio_clipped(audio_clipped),.legacy_unsupported(legacy_unsupported),.legacy_underrun(legacy_underrun));
    reg [7:0] rom[0:4095];integer minor=2,smoke=0,boundary_only=0,cycle=0,checks=0,case_id=-1,wave=0,held_input=0,wave_start=0,trace,adc_changes=0,last_adc=-1;
    reg capture_active=0;
    task automatic check(input bit condition,input string label);
        if(!condition)$fatal(1,"CHECK %s cycle=%0d case=%0d",label,cycle,case_id);checks++;
    endtask
    task automatic step(input integer n);repeat(n)begin @(posedge clk);#1;end endtask
    always @(negedge clk)begin:drive_adc
        integer phase;
        case(wave)
            1:begin phase=((cycle-wave_start)/(CLOCK_HZ/2000000))%512;adc_sample=8'(phase<256?phase:511-phase);end
            2:adc_sample=((cycle-wave_start)/(CLOCK_HZ/700000))%2 ? 8'hff:8'h00;
            3:adc_sample=dac_raw; // Deliberate feedback stimulus: equality at comparison.
            4:adc_sample=dac_raw==0 ? 0:dac_raw-8'd1;
            default:adc_sample=8'(held_input);
        endcase
    end
    always @(posedge clk)begin
        cycle++;
        if(oscillator_enable)rom_data<=rom_addr<4096?rom[rom_addr[11:0]]:8'hff;
        if(capture_active)begin
            if(integer'(adc_sample)!=last_adc)begin
                $fdisplay(trace,"input,%0d,%0d,%0d,%0d,%0d",case_id,cycle,adc_sample,dac_raw,wave);adc_changes++;
            end
            // P2.5 consumed into MD by the pinned core's bit-read micro-operation.
            // Log sampled electrical data, never opcodes or ROM contents.
            if(oscillator_enable && dut.card.mcu.cpu.u_regs.src_sel==BITQ_SRC && dut.card.mcu.cpu.u_regs.dst_sel==MD_DST && dut.card.mcu.cpu.u_regs.op1==8'ha5 && !dut.card.mcu.cpu.sfr_latch)
                $fdisplay(trace,"compare,%0d,%0d,%0d,%0d,%0d",case_id,cycle,adc_sample,dac_raw,wave);
            if(oscillator_enable && dut.card.mcu.x_acc && dut.card.mcu.x_wr)
                $fdisplay(trace,"converted,%0d,%0d,%0d,%0d,%0d",case_id,cycle,dut.card.mcu.xdata,adc_sample,wave);
        end
        last_adc=integer'(adc_sample);
        #1;if(reset_n && mailbox_overrun)$fatal(1,"ADC mailbox overrun");
    end
    task automatic wr(input integer offset,input byte value);
        @(negedge clk);address=20'(io_base)+20'(offset);write_data=value;iow_n=0;step(1);@(negedge clk);iow_n=1;step(1);
    endtask
    task automatic rd(input integer offset,output byte value);
        @(negedge clk);address=20'(io_base)+20'(offset);ior_n=0;#1;value=bus_data;check(bus_drive,"selected host read drives bus");
        step(1);@(negedge clk);ior_n=1;step(1);
    endtask
    task automatic send(input byte value);
        byte status;integer limit=CLOCK_HZ/100;
        do begin rd(12,status);limit--;end while(status[7] && limit>0);check(!status[7],"host command accepted");wr(12,value);
    endtask
    task automatic receive(output byte value);
        byte status;integer limit=CLOCK_HZ/100;
        do begin rd(14,status);limit--;end while(!status[7] && limit>0);check(status[7],"host response arrives");rd(10,value);
    endtask
    task automatic boot;
        byte value;capture_active=0;wr(6,1);step(CLOCK_HZ/250000);wr(6,0);receive(value);check(value==8'haa,"reset response AA");
        check(!dma_req && !irq,"reset cancels DMA and IRQ");
        check(active_profile==(minor==1?1:0),"DSP port reset retains firmware profile");
    endtask
    task automatic begin_case(input integer id,input integer shape,input integer level);
        boot();@(negedge clk);case_id=id;wave=shape;held_input=level;wave_start=cycle;capture_active=1;
        $fdisplay(trace,"begin,%0d,%0d,%0d,%0d,%0d",case_id,cycle,level,shape,0);
    endtask
    task automatic end_case;
        @(negedge clk);capture_active=0;$fdisplay(trace,"end,%0d,%0d,0,0,0",case_id,cycle);
    endtask
    task automatic direct(input integer id,input integer shape,input integer n);
        byte value;
        begin_case(id,shape,0);
        for(integer i=0;i<n;i++)begin
            if(shape==0)begin @(negedge clk);held_input=(i*73+19)%256;step(2);end
            send(8'h20);receive(value);$fdisplay(trace,"host,%0d,%0d,%0d,%0d,%0d",case_id,cycle,int'({1'b0,value}),adc_sample,wave);
            if(shape==0)check(value==8'(held_input),"held direct ADC value");
            if(shape==3)check(value==8'hff,"ADC equality accepts trial bit");
            if(shape==4)check(value==0,"ADC below trial rejects bit");
        end
        end_case();
    endtask
    task automatic wait_dma;
        integer limit=CLOCK_HZ/100;while(!dma_req && limit>0)begin step(1);limit--;end;check(dma_req,"capture DRQ arrives");
    endtask
    task automatic grant(input integer index,input integer delay_cycles);
        byte expected,value;wait_dma();expected=dut.dma_rdata;
        // Vary the input while the converted byte is waiting for the host.
        if(wave==0)begin @(negedge clk);held_input=(index*73+19)%256;end
        repeat(delay_cycles)begin step(1);check(dma_req && dut.dma_rdata==expected,"capture byte and DRQ retained under backpressure");end
        @(negedge clk);aen=1;dack_n=0;ior_n=0;#1;value=bus_data;
        check(dut.dma_ack && dut.dma_from_device && bus_drive,"ISA ADC DMA direction");check(value==expected,"ISA DMA reads pending byte");
        $fdisplay(trace,"dma,%0d,%0d,%0d,%0d,%0d",case_id,cycle,int'({1'b0,value}),adc_sample,wave);step(1);
        check(!dut.card.mcu.bridge.dav_pc && !dma_req,"DMA consumes pending ADC byte");
        check(!dut.card.mcu.bridge.dav_dsp,"DMA capture leaves host command mailbox empty");
        step(3);check(!dut.dma_ack && bus_drive && bus_data==value,"held DMA strobe gives one grant and stable bus byte");
        @(negedge clk);ior_n=1;dack_n=1;aen=0;step(1);
    endtask
    task automatic block(input integer id,input integer command,input integer length,input integer blocks,input integer shape);
        byte ignored;integer limit;
        begin_case(id,shape,0);send(8'h40);send(command>=8'h90 ? 8'd233 : 8'd131);
        if(blocks>1 || command>=8'h90)begin send(8'h48);send(8'(length-1));send(8'((length-1)>>8));send(8'(command));end
        else begin send(8'(command));send(8'(length-1));send(8'((length-1)>>8));end
        for(integer b=0;b<blocks;b++)begin
            for(integer i=0;i<length;i++)grant(b*length+i,i%17==1?CLOCK_HZ/4000:0);
            limit=CLOCK_HZ/100;while(!irq && limit>0)begin step(1);limit--;end;check(irq,"ADC block completion IRQ");
            $fdisplay(trace,"irq,%0d,%0d,%0d,%0d,0",case_id,cycle,b,length);rd(14,ignored);check(!irq,"ADC block IRQ acknowledged");
        end
        end_case();
    endtask
    initial begin
        byte ignored;
        if($value$plusargs("MINOR=%d",minor))begin end;if($value$plusargs("SMOKE=%d",smoke))begin end;if($value$plusargs("BOUNDARY_ONLY=%d",boundary_only))begin end;
        trace=$fopen("trace.csv","w");check(trace!=0,"ADC trace opens");$fdisplay(trace,"event,case,cycle,value,aux,wave");$readmemh("program.mem",rom);
        requested_profile=minor==1?1:0;step(6);reset_n=1;step(2);boot();send(8'he1);receive(ignored);check(ignored==2,"major version");receive(ignored);check(ignored==8'(minor),"minor version");
        if(boundary_only)direct(3,3,4);
        else begin
            direct(0,0,smoke?8:256);direct(1,1,smoke?4:64);direct(2,2,smoke?4:64);direct(3,3,4);direct(4,4,4);
            block(10,8'h24,smoke?8:257,1,0);block(11,8'h24,smoke?8:64,1,1);block(12,8'h2c,smoke?3:17,3,2);
            block(13,8'h99,smoke?8:64,1,1);block(14,8'h98,smoke?3:17,3,2);block(15,8'h24,1,1,0);
            begin_case(16,0,255);send(8'h40);send(8'd131);send(8'h24);send(7);send(0);wait_dma();
            check(dut.dma_rdata==8'hff,"pending ADC byte before reset");step(CLOCK_HZ/4000);
            check(dma_req && dut.dma_rdata==8'hff && !irq,"ungranted capture retained before reset");end_case();boot();
            direct(17,0,1);
        end
        boot();$fclose(trace);$display("PASS ADC DYNAMIC minor=%0d clock=%0d checks=%0d input_changes=%0d",minor,CLOCK_HZ,checks,adc_changes);$finish;
    end
    initial begin #500000000;$fatal(1,"ADC dynamic timeout");end
endmodule
