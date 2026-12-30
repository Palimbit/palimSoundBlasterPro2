// SPDX-License-Identifier: GPL-3.0-or-later
// Host-loaded 4 KiB DSP images. No firmware, initialization file or extra clock.
module sb_firmware_store #(parameter integer BANKS=2,INTEL_RAM=0,
    parameter DEVICE_FAMILY="Cyclone V")(
    input wire clk,reset_n,
    // reset_n invalidates all images; cold_reset authorizes loading and selection.
    input wire cold_reset,requested_bank,
    output reg active_bank,
    output wire profile_pending,
    input wire load_start,load_bank,load_write,load_finish,load_abort,
    input wire [12:0] load_addr,
    input wire [7:0] load_data,
    input wire [31:0] load_expected_crc32,
    output reg busy,load_error,
    output reg [1:0] bank_valid,
    output reg [12:0] bytes_loaded,
    output wire mcu_reset,
    input wire rom_enable,
    input wire [11:0] rom_addr,
    output wire [7:0] rom_data
);
    initial if(BANKS!=1 && BANKS!=2)$error("BANKS must be 1 or 2");
    localparam integer DEPTH=4096*BANKS;
    localparam integer ADDRESS_BITS=BANKS==2?13:12;
    wire [7:0] rom_q;
    reg target_bank;
    reg [31:0] crc,expected_crc;

    function automatic [31:0] crc_byte(input [31:0] previous,input [7:0] data);
        reg [31:0] value;
        integer bit_index;
        begin
            value=previous ^ {24'd0,data};
            for(bit_index=0;bit_index<8;bit_index=bit_index+1)
                value=value[0]?(value>>1)^32'hedb88320:(value>>1);
            crc_byte=value;
        end
    endfunction

    assign profile_pending=requested_bank!=active_bank;
    assign mcu_reset=!reset_n || cold_reset || busy || !bank_valid[active_bank];
    assign rom_data=mcu_reset?8'hff:rom_q;
    wire accept_byte=reset_n && cold_reset && busy && load_write &&
        !load_start && !load_finish && !load_abort &&
        bytes_loaded<13'd4096 && load_addr==bytes_loaded;
    wire [ADDRESS_BITS-1:0] write_address;
    wire [ADDRESS_BITS-1:0] read_address;
    generate if(BANKS==2)begin:two_banks
        assign write_address={target_bank,load_addr[11:0]};
        assign read_address={active_bank,rom_addr};
    end else begin:one_bank
        assign write_address=load_addr[11:0];
        assign read_address=rom_addr;
    end endgenerate

    // Read and write share one physical address/enable, on the same clock.
    // RAM has no reset/initialization and is inaccessible until committed.
    wire memory_enable=accept_byte || (rom_enable && !mcu_reset);
    wire [ADDRESS_BITS-1:0] memory_address=accept_byte?write_address:read_address;
    generate if(INTEL_RAM!=0)begin:intel_memory
        // Explicit single-port primitive avoids ambiguous Cyclone IV inference.
        // The external Intel simulation library is used to qualify this branch.
        altsyncram #(.operation_mode("SINGLE_PORT"),.width_a(8),
            .widthad_a(ADDRESS_BITS),.numwords_a(DEPTH),
            .outdata_reg_a("UNREGISTERED"),.read_during_write_mode_port_a("NEW_DATA_NO_NBE_READ"),
            .intended_device_family(DEVICE_FAMILY),.init_file("UNUSED"),
            .power_up_uninitialized("TRUE")) ram(
            .clock0(clk),.clocken0(memory_enable),.aclr0(1'b0),
            .address_a(memory_address),.addressstall_a(1'b0),
            .data_a(load_data),.wren_a(accept_byte),.rden_a(1'b1),
            .byteena_a(1'b1),.q_a(rom_q));
    end else begin:behavioral_memory
        // Portable behavioral oracle; not the validated Intel synthesis branch.
        reg [7:0] storage[0:DEPTH-1];
        reg [7:0] q;
        always @(posedge clk)if(memory_enable)begin
            if(accept_byte)storage[memory_address]<=load_data;
            q<=storage[memory_address];
        end
        assign rom_q=q;
    end endgenerate

    always @(posedge clk)begin
        if(!reset_n)begin
            active_bank<=0;
            bank_valid<=0;
            busy<=0;
            load_error<=0;
            bytes_loaded<=0;
            target_bank<=0;
            crc<=32'hffffffff;
            expected_crc<=0;
        end else begin
            if(cold_reset)active_bank<=requested_bank;
            if(busy && !cold_reset)begin
                // The host must hold whole-machine reset through completion.
                busy<=0;
                load_error<=1;
            end else if(load_abort)begin
                busy<=0;
                load_error<=1;
            end else if(load_start)begin
                if(!cold_reset || busy || load_write || load_finish)begin
                    busy<=0;
                    load_error<=1;
                end else begin
                    target_bank<=load_bank;
                    if(BANKS==1)bank_valid<=0;
                    else bank_valid[load_bank]<=0;
                    busy<=1;
                    load_error<=0;
                    bytes_loaded<=0;
                    crc<=32'hffffffff;
                    expected_crc<=load_expected_crc32;
                end
            end else if(busy)begin
                if(load_finish)begin
                    busy<=0;
                    if(!load_write && bytes_loaded==13'd4096 &&
                       (crc ^ 32'hffffffff)==expected_crc)begin
                        bank_valid[target_bank]<=1;
                    end else load_error<=1;
                end else if(load_write)begin
                    if(accept_byte)begin
                        bytes_loaded<=bytes_loaded+13'd1;
                        crc<=crc_byte(crc,load_data);
                    end else begin
                        busy<=0;
                        load_error<=1;
                    end
                end
            end else if(load_write || load_finish)load_error<=1;
        end
    end
endmodule
