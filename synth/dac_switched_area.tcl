# SPDX-License-Identifier: GPL-3.0-or-later
package require ::quartus::project
package require ::quartus::flow
set root [file normalize [file join [file dirname [info script]] ..]]
set target [lindex $quartus(args) 0]
set rate [lindex $quartus(args) 1]
if {$target eq "cv"} {
    set family "Cyclone V"
    set device 5CSEBA6U23I7
} elseif {$target eq "civ"} {
    set family "Cyclone IV E"
    set device EP4CE55F23C8
} else {error "choose cv or civ"}
if {$rate ne "192000" && $rate ne "384000"} {error "unsupported rate"}
project_new sb_dac_switched_area -overwrite
set_global_assignment -name FAMILY $family
set_global_assignment -name DEVICE $device
set_global_assignment -name TOP_LEVEL_ENTITY sb_dac_switched
set_parameter -name SAMPLE_HZ $rate
set_global_assignment -name SEARCH_PATH [file join $root rtl analog]
set_global_assignment -name SYSTEMVERILOG_FILE [file join $root rtl analog sb_dac_switched.sv]
set_global_assignment -name PROJECT_OUTPUT_DIRECTORY reports
set_global_assignment -name NUM_PARALLEL_PROCESSORS 2
export_assignments
execute_module -tool map
project_close
