// SPDX-License-Identifier: GPL-3.0-or-later
`timescale 1ns/1ps
module sb_mister_tb;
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
    reg device_valid=0,device_write=0;
    reg [7:0] device_data=0;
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
    task automatic grant(input bit capture,input byte data,input byte expected);
        integer timeout;timeout=100000;
        while(!dma_req && timeout>0)begin step(1);timeout--;end
        check(dma_req,"synchronized DMA request");
        @(negedge service_clk);device_write=!capture;device_data=data;device_valid=1;
        timeout=100000;
        while(!device_ready && timeout>0)begin step(1);timeout--;end
        check(timeout>0 && (!capture || device_rdata==expected),"coherent DMA byte response");
        step(1);@(negedge service_clk);device_valid=0;step(8);
    endtask
    initial begin
        byte data;integer nonzero;
        $readmemh("creative.mem",creative);$readmemh("anchor.mem",anchor);
        step(16);@(negedge service_clk);power_reset_n=1;manual_reset_n=1;step(64);
        read_port('h388,data);check(data==6,"power-on applies persisted AdLib choice");
        read_port('h1234,data);check(data==8'ha7,"unselected access reaches original machine");
        // PC Speaker must survive card mute and absence, with the original filter.
        for(integer n=0;n<10000;n++)begin
            step(1);check(audio_left==speaker_reference && audio_right==speaker_reference,"PC Speaker independent of card volume");
            if(audio_left!=0)speaker_nonzero++;
        end
        check(speaker_nonzero>100,"speaker activity coverage");
        requested_card=2;upload(0);$display("MARK first image loaded %t",$time);boot(0);$display("MARK first boot %t",$time);
        send(8'he0);send(8'h69);receive(8'h96);
        upload(1);check(bank_valid_service==3,"two downloaded images coexist");boot(0);
        requested_bank=1;boot(0);check(dut.card.active_bank==0,"DSP reset does not apply firmware menu");
        reset_machine();boot(1);
        send(8'hd1);send(8'h40);send(8'd156);send(8'h14);send(0);send(0);grant(0,8'h72,0);
        step(2000);check(dut.card.dac_raw==8'h72,"DMA reaches firmware DAC");
        boot(1);send(8'h40);send(8'd156);send(8'h24);send(0);send(0);grant(1,0,8'h80);
        step(10000);check(irq,"capture IRQ crosses to PIC domain");read_port('h22e,data);step(8);check(!irq,"status read acknowledges synchronized IRQ");
        // Timer status must be the same through AdLib and SB aliases.
        fm(4,8'h80);fm(2,8'hff);fm(4,1);step(3000);read_port('h228,data);check(data==8'hc6,"shared OPL timer via base alias");
        fm(4,8'h80);fm(4,0);
        fm('h20,'h01);fm('h23,'h01);fm('h40,'h10);fm('h43,'h00);
        fm('h60,'hf0);fm('h63,'hf0);fm('h80,'h77);fm('h83,'h77);fm('ha0,'h98);fm('hb0,'h31);
        speaker_volume=3;card_volume=0;nonzero=0;
        repeat(30000)begin step(1);if(audio_left!=0 || audio_right!=0)nonzero++;end
        check(nonzero>100,"card audio survives speaker mute");
        if(dut.COMPACT_PCM!=0)for(integer setting=0;setting<4;setting++)begin
            @(negedge service_clk);card_volume=2'(setting);
            step(1000); // CDC plus at least one 48 kHz output sample.
            check(dut.volume_sync==setting,"card volume converges in sound domain");
            case(setting)
                0:check(dut.card.volume_setting==3,"full PCM gain");
                1:check(dut.card.volume_setting==2,"half PCM gain");
                2:check(dut.card.volume_setting==1,"quarter PCM gain");
                3:check(dut.card.volume_setting==0,"mute PCM gain");
            endcase
            nonzero=0;
            repeat(1000)begin
                step(1);
                check(audio_left==dut.held_left && audio_right==dut.held_right,"no duplicate PCM attenuation");
                if(audio_left!=0 || audio_right!=0)nonzero++;
            end
            check(setting==3 ? nonzero==0 : nonzero>100,"PCM live volume activity");
        end
        card_volume=3;step(1000);
        repeat(300)begin step(1);check(audio_left==0 && audio_right==0,"both independent volumes mute");end
        speaker_volume=0;
        requested_card=0;reset_machine();
        repeat(3000)begin step(1);check(audio_left==speaker_reference && audio_right==speaker_reference,"None keeps PC Speaker");end
        read_port('h388,data);check(data==8'hff,"None returns absent OPL");read_port('h22e,data);check(data==8'hff,"None returns absent DSP");
        check(!dma_req && !irq,"None releases DMA and IRQ");
        // Rejected transfers never erase the other valid bank or execute bytes.
        upload(0,4096,2000);check(bank_valid_service==2,"CRC failure preserves other bank");
        upload(0,4095);check(bank_valid_service==2,"short file preserves other bank");
        upload(0,4097);check(bank_valid_service==2,"long file preserves other bank");
        upload(0,4096,-1,17);check(bank_valid_service==2,"high address cannot wrap into image");
        upload(0);check(bank_valid_service==3 && !fault,"valid reload clears transfer fault");
        $display("PASS MISTER checks=%0d firmware_profiles=2 malformed=4 dma_duplex=1 speaker_nonzero=%0d",checks,speaker_nonzero);$finish;
    end
    initial begin #1000000000;$fatal(1,"MiSTer integration timeout");end
endmodule
