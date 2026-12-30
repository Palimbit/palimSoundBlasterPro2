// SPDX-License-Identifier: GPL-3.0-or-later
`timescale 1ns/1ps
module sb_mister_dma_tb;
    reg service_clk=0,sound_clk=0;
    always #17.778 service_clk=~service_clk;
    initial begin #3;forever #10 sound_clk=~sound_clk;end
    reg power_reset_n=0,manual_reset_n=0;
    wire machine_reset_n=manual_reset_n && !firmware_hold;
    reg [1:0] requested_card=1,card_volume=3,speaker_volume=0;
    reg requested_bank=0,requested_cms=1,requested_gameport=1;
    reg ioctl_download=0,ioctl_wr=0;
    reg [15:0] ioctl_index=0;
    reg [26:0] ioctl_addr=0;
    reg [7:0] ioctl_dout=0;
    wire ioctl_wait,firmware_hold,fault;
    reg req_valid=0,req_io=1,req_write=0,req_inta=0;
    reg [19:0] req_addr=0;
    reg [7:0] req_data=0;
    wire req_ready,rsp_valid,rsp_error,next_valid;
    wire [7:0] rsp_data;
    wire device_valid,device_write;
    wire [7:0] device_data;
    wire device_ready,dma_req,irq;
    wire [7:0] device_rdata;
    reg speaker_bit=0;
    wire signed [15:0] audio_left,audio_right;
    wire [1:0] bank_valid_service;
    sb_mister_pcs86 #(.INTEL_RAM(0)) dut(.*,
        .next_ready(1'b1),.next_rsp(next_valid),.next_error(1'b0),.next_data(8'ha7));
    wire signed [15:0] speaker_reference;
    pcs86_audio_mix reference_speaker(.clk(service_clk),.reset_n(machine_reset_n),
        .speaker_bit(speaker_bit),.speaker_volume(speaker_volume),.adlib_pcm(16'sd0),.pcm(speaker_reference));
    reg [7:0] creative[0:4095],anchor[0:4095];
    integer checks=0,cycles=0,speaker_nonzero=0;
    always @(posedge service_clk)begin
        cycles++;
        if(cycles%43==0)speaker_bit<=!speaker_bit;
    end
    task automatic check(input bit condition,input string message);
        checks++;if(!condition)begin
            $display("DIAG card=%0d bank=%0d valid=%b reset=%b p3=%h dav_dsp=%b pc=%h endpoint=%0d io=%h held=%h fault=%b",dut.active_card,dut.card.active_bank,bank_valid_service,dut.card.mcu.rst,dut.card.mcu.p3,dut.card.mcu.bridge.dav_dsp,dut.card.mcu.rom_addr,dut.endpoint.state,dut.io_addr,dut.endpoint.held,fault);
            $fatal(1,"%s",message);
        end
    endtask
    task automatic step(input integer n);repeat(n)begin @(posedge service_clk);#1;end endtask
    task automatic access(input integer address,input bit writing,input byte data,output byte result);
        integer timeout;bit immediate;
        @(negedge service_clk);req_addr=20'(address);req_write=writing;req_data=data;req_valid=1;#1;
        timeout=100000;
        while(!req_ready && timeout>0)begin step(1);timeout--;end
        check(timeout>0,"PCS86 request accepted");
        immediate=rsp_valid;result=rsp_data;step(1);@(negedge service_clk);req_valid=0;
        if(!immediate)begin
            while(!rsp_valid && timeout>0)begin step(1);timeout--;end
            check(timeout>0 && !rsp_error,"PCS86 response arrives");result=rsp_data;
        end
        step(3);
    endtask
    task automatic write_port(input integer address,input byte data);byte ignored;access(address,1,data,ignored);endtask
    task automatic read_port(input integer address,output byte data);access(address,0,0,data);endtask
    task automatic send(input byte data);
        // Anchor's real D1 ramp lasts about 13 ms; a queued command must wait.
        byte status;integer timeout;timeout=100000;
        do begin read_port('h22c,status);timeout--;end while(status[7] && timeout>0);
        check(!status[7],"DSP accepts command across CDC");write_port('h22c,data);
    endtask
    task automatic receive(input byte expected);
        byte status,data;integer timeout;timeout=100000;
        do begin read_port('h22e,status);timeout--;end while(!status[7] && timeout>0);
        check(status[7],"DSP responds across CDC");read_port('h22a,data);
        check(data==expected,$sformatf("DSP reply got=%02h expected=%02h",data,expected));
    endtask
    task automatic boot(input bit bank);
        write_port('h226,1);step(128);write_port('h226,0);receive(8'haa);
        send(8'he1);receive(2);receive(bank?1:2);
    endtask
    task automatic reset_machine;
        @(negedge service_clk);manual_reset_n=0;step(32);@(negedge service_clk);manual_reset_n=1;step(32);
    endtask
    task automatic upload(input bit bank,input integer length=4096,input integer corruption=-1,input integer bad_addr=-1);
        integer timeout;byte value;
        @(negedge service_clk);ioctl_index=bank?16'd2:16'd1;ioctl_download=1;
        step(2);check(firmware_hold,"download holds whole machine reset");
        for(integer address=0;address<length;address++)begin
            timeout=100000;
            while(ioctl_wait && timeout>0)begin step(1);timeout--;end
            check(timeout>0,"ioctl flow control completes");
            @(negedge service_clk);ioctl_addr=address==bad_addr?27'd8192:27'(address);
            value=bank?anchor[address%4096]:creative[address%4096];
            ioctl_dout=address==corruption?value^8'h01:value;ioctl_wr=1;
            step(1);@(negedge service_clk);ioctl_wr=0;
        end
        @(negedge service_clk);ioctl_download=0;
        timeout=100000;
        while(firmware_hold && timeout>0)begin step(1);timeout--;end
        check(timeout>0,"download completion releases reset");step(64);
        check(bank_valid_service[bank]==(length==4096 && corruption<0 && bad_addr<0),"ioctl commit validates complete image");
        check(fault==(length!=4096 || corruption>=0 || bad_addr>=0),"ioctl error status");
    endtask
    task automatic fm(input byte address,input byte value,input bit alias_pair=0);
        write_port(alias_pair?'h228:'h388,address);write_port(alias_pair?'h229:'h389,value);
    endtask
    reg programming_valid=0;
    reg [19:0] programming_addr=0;
    reg [7:0] programming_data=0;
    wire programming_ready,programming_response;
    wire dma_hold,dma_fault,memory_valid,memory_write;
    wire [19:0] memory_addr;
    wire [7:0] memory_data;
    wire [1:0] device_channel;
    wire raw_device_valid;
    reg memory_response=0;
    reg [7:0] memory_read_data=0;
    reg [7:0] ram[0:65535];
    integer memory_reads=0,memory_writes=0;
    pcs86_dma_xta_byte controller(.clk(service_clk),.reset_n(machine_reset_n),
        .req_valid(programming_valid),.req_io(1'b1),.req_write(1'b1),.req_inta(1'b0),
        .req_addr(programming_addr),.req_data(programming_data),.req_ready(programming_ready),
        .rsp_valid(programming_response),.rsp_data(),.rsp_error(),
        .next_valid(),.next_ready(1'b1),.next_rsp(1'b0),.next_error(1'b0),.next_io(),.next_write(),.next_inta(),
        .next_addr(),.next_data(),.next_rdata(8'hff),.dreq({2'b00,dma_req,1'b0}),.dma_grant(dma_hold),
        .dma_hold(dma_hold),.dma_release_safe(),.dma_fault(dma_fault),
        .memory_valid(memory_valid),.memory_ready(1'b1),.memory_rsp(memory_response),.memory_error(1'b0),
        .memory_write(memory_write),.memory_addr(memory_addr),.memory_data(memory_data),.memory_rdata(memory_read_data),
        .device_tc(),.device_cycle_done(),.device_valid(raw_device_valid),.device_write(device_write),
        .device_channel(device_channel),.device_data(device_data),.device_ready(device_ready),.device_rdata(device_rdata));
    assign device_valid=raw_device_valid && device_channel==1;
    always @(posedge service_clk)begin
        memory_response<=0;
        if(!machine_reset_n)begin memory_reads<=0;memory_writes<=0;end
        else begin
            if(dma_fault || fault)$fatal(1,"real 8237 transport fault");
            if(memory_valid)begin
                if(memory_addr[19:16]!=0)$fatal(1,"DMA page unexpectedly changed");
                memory_response<=1;memory_read_data<=ram[memory_addr[15:0]];
                if(memory_write)begin ram[memory_addr[15:0]]<=memory_data;memory_writes<=memory_writes+1;end
                else memory_reads<=memory_reads+1;
            end
        end
    end
    task automatic dma_register(input integer address,input byte data);
        integer timeout;
        @(negedge service_clk);programming_addr=20'(address);programming_data=data;programming_valid=1;
        timeout=10000;
        while(!programming_ready && timeout>0)begin step(1);timeout--;end
        check(timeout>0,"8237 programming ready");step(1);@(negedge service_clk);programming_valid=0;
        while(!programming_response && timeout>0)begin step(1);timeout--;end
        check(timeout>0,"8237 programming response");step(2);
    endtask
    task automatic program_dma(input bit capture);
        dma_register(10,5);dma_register(12,0);
        dma_register(2,8'h34);dma_register(2,8'h12);
        dma_register(3,15);dma_register(3,0);dma_register('h83,0);
        dma_register(11,capture?8'h45:8'h49);dma_register(10,1);
    endtask
    task automatic wait_irq;
        integer timeout;timeout=1000000;
        while(!irq && timeout>0)begin step(1);timeout--;end
        check(timeout>0,"real DMA block IRQ");
    endtask
    initial begin
        byte data;integer before_reads,before_writes;
        $readmemh("creative.mem",creative);$readmemh("anchor.mem",anchor);
        step(16);@(negedge service_clk);power_reset_n=1;manual_reset_n=1;requested_card=2;
        step(64);
        for(integer bank=0;bank<2;bank++)begin
            requested_bank=1'(bank);upload(1'(bank));boot(1'(bank));
            for(integer n=0;n<16;n++)ram['h1234+n]=8'(n*37+19);
            program_dma(0);before_reads=memory_reads;
            send(8'hd1);send(8'h40);send(8'd156);send(8'h14);send(15);send(0);
            wait_irq();step(32);
            check(memory_reads-before_reads==16,"8237 playback transfers sixteen memory bytes");
            check(dut.card.dac_raw==8'(15*37+19),"8237 playback reaches firmware DAC");
            read_port('h22e,data);step(8);check(!irq,"playback IRQ acknowledgement");
            boot(1'(bank));program_dma(1);before_writes=memory_writes;
            send(8'h40);send(8'd156);send(8'h24);send(15);send(0);
            wait_irq();step(32);
            check(memory_writes-before_writes==16,"8237 capture transfers sixteen memory bytes");
            for(integer n=0;n<16;n++)check(ram['h1234+n]==8'h80,"8237 captured byte memory content");
            read_port('h22e,data);step(8);check(!irq,"capture IRQ acknowledgement");
        end
        $display("PASS MISTER DMA real_8237=1 profiles=2 playback_bytes=32 capture_bytes=32 checks=%0d",checks);$finish;
    end
    initial begin #1000000000;$fatal(1,"MiSTer integration timeout");end
endmodule
