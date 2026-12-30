# SPDX-License-Identifier: GPL-3.0-or-later
# Run from a fresh build directory: quartus_sh -t /path/synth/area.tcl cv|civ
package require ::quartus::project
package require ::quartus::flow
set root [file normalize [file join [file dirname [info script]] ..]]
set target [lindex $quartus(args) 0]
if {$target eq "cv"} {
    set family "Cyclone V"
    set device 5CSEBA6U23I7
} elseif {$target eq "civ"} {
    set family "Cyclone IV E"
    set device EP4CE55F23C8
} else { error "Choose cv or civ" }
project_new sb_area -overwrite
set_global_assignment -name FAMILY $family
set_global_assignment -name DEVICE $device
set_global_assignment -name TOP_LEVEL_ENTITY sb_byte_bus
set_global_assignment -name SYSTEMVERILOG_FILE [file join $root rtl sb_dsp.sv]
set_global_assignment -name SYSTEMVERILOG_FILE [file join $root rtl sb_byte_bus.sv]
set_global_assignment -name PROJECT_OUTPUT_DIRECTORY reports
set_global_assignment -name NUM_PARALLEL_PROCESSORS 2
export_assignments
execute_module -tool map
project_close
