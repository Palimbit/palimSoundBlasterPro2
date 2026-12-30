// SPDX-License-Identifier: GPL-3.0-or-later
`timescale 1ns/1ps
// Exercise the actual read-only host modules, including all five synchronizer
// pairs receiving the loader's targeted asynchronous-clear timing exception.
module sb_mister_reset_tb;
    reg cpu_clk=0,service_clk=0,memory_clk=0;
    always #10 cpu_clk=~cpu_clk;
    always #17.778 service_clk=~service_clk;
    always #5.926 memory_clk=~memory_clk;
    reg power_n=0,hold_reset=1;
    wire reset_n=power_n && !hold_reset;
    pcs86_lowram_router route(.clk(cpu_clk),.cold_reset_n(reset_n),.client_reset_n(reset_n),
        .pause_request(1'b0),.cache_ack(1'b0),.qvalid(1'b0),.fast_drained(1'b1));
    pcs86_cpu_read_buffer #(.INDEX_BITS(4)) cache(.clk(cpu_clk),.cold_reset_n(reset_n),.reset_n(reset_n),
        .enabled(1'b0),.ram_profile(2'd1),.coherence_request(1'b0),.req_valid(1'b0));
    pcs86_bios_transaction_cdc crossing(.reset_n(reset_n),.src_clk(cpu_clk),.dst_clk(service_clk),
        .s_req_valid(1'b0),.m_req_ready(1'b0),.m_rsp_valid(1'b0));
    pcs86_fast_lowram ram(.cpu_clk(cpu_clk),.memory_clk(memory_clk),.cold_reset_n(reset_n),
        .valid(1'b0),.mem_ready(1'b1),.mem_initialized(1'b1),.mem_done(1'b0),.mem_read_valid(1'b0));
    integer checks=0;
    task check_chains(input [1:0] expected);
        begin
            if({route.release_sync,cache.control_release,ram.memory_bridge.src_release,
                crossing.src_release,ram.release_sync}!=={5{expected}})$fatal(1,"reset release chain differs");
            checks++;
        end
    endtask
    initial begin
        #1;power_n=1;
        for(integer phase=0;phase<256;phase++)begin
            hold_reset=1;#0.001;check_chains(0);
            // Vary release relative to the continuously running host clocks.
            #(1.137+phase*0.071);hold_reset=0;
            @(posedge cpu_clk);#0.001;check_chains(1);
            @(posedge cpu_clk);#0.001;check_chains(3);
            #(0.231+phase*0.029);hold_reset=1;#0.001;check_chains(0);
            repeat(2)@(negedge cpu_clk);
        end
        $display("PASS MISTER RESET phases=256 chains=5 checks=%0d",checks);$finish;
    end
    initial begin #100000;$fatal(1,"reset timeout");end
endmodule
