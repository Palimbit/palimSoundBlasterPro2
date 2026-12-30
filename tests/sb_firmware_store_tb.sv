// SPDX-License-Identifier: GPL-3.0-or-later
`timescale 1ns/1ps
module sb_firmware_store_tb #(parameter integer BANKS=2,INTEL_RAM=0,
    parameter DEVICE_FAMILY="Cyclone V");
    reg clk=0;
    always #5 clk=~clk;
    reg reset_n=0,cold_reset=1,requested_bank=0;
    reg load_start=0,load_bank=0,load_write=0,load_finish=0,load_abort=0;
    reg [12:0] load_addr=0;
    reg [7:0] load_data=0;
    reg [31:0] load_expected_crc32=0;
    wire active_bank,profile_pending,busy,load_error,mcu_reset;
    wire [1:0] bank_valid;
    wire [12:0] bytes_loaded;
    reg rom_enable=1;
    reg [11:0] rom_addr=0;
    wire [7:0] rom_data;
    reg [7:0] vectors[0:8191];
    reg [31:0] crc0,crc1,prefix_crc;
    integer checks=0;
    sb_firmware_store #(.BANKS(BANKS),.INTEL_RAM(INTEL_RAM),.DEVICE_FAMILY(DEVICE_FAMILY)) dut(.*);
    task automatic tick;
        @(posedge clk);#1;@(negedge clk);
    endtask
    task automatic check(input bit condition,input string message);
        checks=checks+1;
        if(!condition)$fatal(1,"%s",message);
    endtask
    task automatic start_image(input bit bank,input [31:0] expected);
        cold_reset=1;requested_bank=bank;
        load_bank=bank;load_expected_crc32=expected;load_start=1;tick();load_start=0;
        check(busy && !load_error && !bank_valid[bank] && mcu_reset,"start invalidates target and holds MCU");
        // Inputs must be captured at start, not observed live during transfer.
        load_bank=~bank;load_expected_crc32=0;
    endtask
    task automatic send_bytes(input bit bank,input integer count,input integer corrupt_at=-1);
        integer address;
        for(address=0;address<count;address=address+1)begin
            load_addr=13'(address);load_data=vectors[integer'(bank)*4096+address];
            if(address==corrupt_at)load_data=load_data^8'h01;
            if(address%127==19)begin
                load_write=0;tick();
                check(bytes_loaded==13'(address),"host stalls never count as bytes");
            end
            load_write=1;tick();
        end
        load_write=0;
    endtask
    task automatic finish_image;
        load_finish=1;tick();load_finish=0;
    endtask
    task automatic read_image(input bit bank,input integer count);
        integer address;
        reg [7:0] previous;
        cold_reset=0;tick();
        check(!mcu_reset && active_bank==bank,"committed image can run");
        rom_enable=1;
        for(address=0;address<count;address=address+1)begin
            rom_addr=12'(address);tick();
            check(rom_data==vectors[integer'(bank)*4096+address],"stored byte and ROM bank match independent fixture");
        end
        previous=rom_data;rom_enable=0;rom_addr=12'hfaf;tick();
        check(rom_data==previous,"synchronous ROM output holds without enable");
        rom_enable=1;
    endtask
    initial begin
        if(!$value$plusargs("CRC0=%h",crc0))$fatal(1,"missing CRC0");
        if(!$value$plusargs("CRC1=%h",crc1))$fatal(1,"missing CRC1");
        if(!$value$plusargs("PREFIX_CRC=%h",prefix_crc))$fatal(1,"missing prefix CRC");
        $readmemh("synthetic-images.mem",vectors);
        tick();reset_n=1;tick();cold_reset=0;tick();
        check(bank_valid==0 && mcu_reset && rom_data==8'hff,"empty RAM never boots or exposes unknown data");

        start_image(0,crc0);send_bytes(0,4096);
        check(!bank_valid[0] && busy,"4096 bytes alone do not commit image");
        finish_image();check(bank_valid[0] && !busy && !load_error,"complete CRC checked image commits");
        read_image(0,4096);
        requested_bank=1;repeat(3)tick();
        check(active_bank==0 && profile_pending && !mcu_reset,"profile changes require cold reset");
        load_start=1;load_bank=0;tick();load_start=0;
        check(load_error && bank_valid[0] && !busy && !mcu_reset,"live reload is rejected without damaging running ROM");
        read_image(0,32);

        cold_reset=1;tick();cold_reset=0;tick();
        check(active_bank==1 && mcu_reset,"cold selection of missing bank cannot boot");
        start_image(1,crc1);send_bytes(1,4096);finish_image();
        check(bank_valid[1] && !load_error,"second logical profile commits");
        check(bank_valid[0]==(BANKS==2),"single bank replaces prior image; double bank retains it");
        read_image(1,4096);
        cold_reset=1;requested_bank=0;tick();cold_reset=0;tick();
        check(mcu_reset==(BANKS==1),"cold reset retains valid ROMs independently of IRAM reset");
        if(BANKS==2)read_image(0,64);

        // Use the CORRECT CRC of a short prefix, so CRC alone cannot catch truncation.
        start_image(1,prefix_crc);send_bytes(1,10);finish_image();
        check(load_error && !bank_valid[1] && !busy,"partial image is rejected even with matching prefix CRC");
        check(bank_valid[0]==(BANKS==2),"failed upload preserves independent bank");

        start_image(1,crc1);send_bytes(1,4096,1357);finish_image();
        check(load_error && !bank_valid[1],"corrupt image is rejected");
        start_image(1,crc1^32'h1);send_bytes(1,4096);finish_image();
        check(load_error && !bank_valid[1],"wrong expected CRC is rejected");

        start_image(1,crc1);send_bytes(1,1);load_write=1;load_addr=0;tick();load_write=0;
        check(load_error && !busy && bytes_loaded==1 && !bank_valid[1],"duplicate byte aborts upload");
        start_image(1,crc1);load_write=1;load_addr=1;tick();load_write=0;
        check(load_error && !busy && bytes_loaded==0,"skipped address aborts upload");
        start_image(1,crc1);load_write=1;load_addr=4096;tick();load_write=0;
        check(load_error && !busy && !bank_valid[1],"out of range address cannot alias first byte");
        start_image(1,crc1);send_bytes(1,4096);load_write=1;load_addr=4096;tick();load_write=0;
        check(load_error && !busy && !bank_valid[1],"4097th byte aborts upload");

        start_image(1,crc1);send_bytes(1,29);load_abort=1;tick();load_abort=0;
        check(load_error && !busy && !bank_valid[1],"explicit abort never commits");
        start_image(1,crc1);send_bytes(1,4095);
        load_addr=4095;load_data=vectors[8191];load_write=1;load_finish=1;tick();load_write=0;load_finish=0;
        check(load_error && !busy && !bank_valid[1],"finish cannot share the final byte edge");
        start_image(1,crc1);load_start=1;tick();load_start=0;
        check(load_error && !busy && !bank_valid[1],"nested start aborts transaction");
        start_image(1,crc1);send_bytes(1,8);cold_reset=0;tick();
        check(load_error && !busy && !bank_valid[1] && mcu_reset,"early reset release aborts incomplete upload");

        start_image(1,crc1);send_bytes(1,4096);finish_image();read_image(1,4096);
        reset_n=0;tick();reset_n=1;tick();
        check(bank_valid==0 && mcu_reset && rom_data==8'hff,"loader reset invalidates all retained RAM");
        load_finish=1;tick();load_finish=0;
        check(load_error && bank_valid==0,"finish without a transaction is rejected");
        $display("PASS FIRMWARE STORE banks=%0d checks=%0d bytes_per_image=4096 synthetic_only=1",BANKS,checks);
        $finish;
    end
    initial begin #5000000;$fatal(1,"firmware store timeout");end
endmodule
