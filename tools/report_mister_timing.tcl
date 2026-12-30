# SPDX-License-Identifier: GPL-3.0-or-later
# Run from the isolated fitted project: quartus_sta -t <this script>.
project_open -revision PCS86Snark PCS86Snark
create_timing_netlist
read_sdc
update_timing_netlist
set reset_targets [get_registers {*|system|fast_lowram_path.route|release_sync[*] *|system|cpu_buffer|control_release[*] *|system|fast_lowram_path.ram|memory_bridge|src_release[*] *|system|crossing|src_release[*] *|system|fast_lowram_path.ram|release_sync[*]}]
set output [open snark-reset-targets.rpt w]
puts $output "Asynchronous loader reset exception endpoints: [get_collection_size $reset_targets]"
foreach_in_collection node $reset_targets {puts $output [get_register_info -name $node]}
close $output
set output [open snark-mcu-tick-targets.rpt w]
foreach {label pattern} {CPU {*|sound|card|mcu|cpu|*} IRAM_BYTES {*|sound|card|mcu|memory|storage*} IRAM_Q {*|sound|card|mcu|memory|q[*]} MOVX_READ {*|sound|card|mcu|xread_q[*]}} {
    puts $output "$label: [get_collection_size [get_registers $pattern]]"
}
puts $output "Setup: 2 cycles; hold correction: 1 cycle; minimum functional cen separation at 50 MHz: 4 cycles"
close $output
report_timing -setup -npaths 20 -detail full_path -file snark-setup-paths.rpt
report_timing -recovery -npaths 20 -detail full_path -file snark-recovery-paths.rpt
project_close
