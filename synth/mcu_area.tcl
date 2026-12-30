# SPDX-License-Identifier: GPL-3.0-or-later
# Run via tools/synthesize_mcu.py, with generated GPL microcode in the cwd.
package require ::quartus::project
package require ::quartus::flow
set root [file normalize [file join [file dirname [info script]] ..]]
set target [lindex $quartus(args) 0]
set profiles [expr {[lindex $quartus(args) 1] eq "profiles"}]
set pro2 [expr {[lindex $quartus(args) 1] eq "pro2"}]
if {$target eq "cv"} {
    set family "Cyclone V"
    set device 5CSEBA6U23I7
} elseif {$target eq "civ"} {
    set family "Cyclone IV E"
    set device EP4CE55F23C8
} else { error "Choose cv or civ" }
project_new sb_mcu_area -overwrite
set_global_assignment -name FAMILY $family
set_global_assignment -name DEVICE $device
set_global_assignment -name TOP_LEVEL_ENTITY [expr {$profiles ? "sb_profiles" : "sb_mcu"}]
set_global_assignment -name SEARCH_PATH [pwd]
if {$pro2} { set_parameter -name PRO2 1 }
foreach name {jt8051 jt8051_ctrl jt8051_regs jt8051_alu jt8051_periph jt8051_serial} {
    set_global_assignment -name VERILOG_FILE [file join $root reference jtcores modules jt8051 hdl ${name}.v]
}
set_global_assignment -name SYSTEMVERILOG_FILE [file join $root rtl mcu sb_mcu_bridge.sv]
set_global_assignment -name SYSTEMVERILOG_FILE [file join $root rtl mcu sb_mcu_iram.sv]
set_global_assignment -name SYSTEMVERILOG_FILE [file join $root rtl mcu sb_mcu.sv]
if {$profiles} {
    set_global_assignment -name SYSTEMVERILOG_FILE [file join $root rtl sb_dsp.sv]
    set_global_assignment -name SYSTEMVERILOG_FILE [file join $root rtl sb_profiles.sv]
}
set_global_assignment -name PROJECT_OUTPUT_DIRECTORY reports
set_global_assignment -name NUM_PARALLEL_PROCESSORS 2
export_assignments
execute_module -tool map
project_close
