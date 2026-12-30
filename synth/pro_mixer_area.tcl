# SPDX-License-Identifier: GPL-3.0-or-later
# Analysis & Synthesis of one Sound Blaster Pro block alone: the mixer register
# file (default) or another module of rtl/card named as second argument.
# quartus_sh -t synth/pro_mixer_area.tcl cv|civ [module]   (run in an empty build folder)
package require ::quartus::project
package require ::quartus::flow
set root [file normalize [file join [file dirname [info script]] ..]]
set target [lindex $quartus(args) 0]
set entity [lindex $quartus(args) 1]
if {$entity eq ""} { set entity sb_pro_mixer }
if {$target eq "cv"} {
    set family "Cyclone V"
    set device 5CSEBA6U23I7
} elseif {$target eq "civ"} {
    set family "Cyclone IV E"
    set device EP4CE55F23C8
} else { error "Choose cv or civ" }
project_new ${entity}_area -overwrite
set_global_assignment -name FAMILY $family
set_global_assignment -name DEVICE $device
set_global_assignment -name TOP_LEVEL_ENTITY $entity
set_global_assignment -name SYSTEMVERILOG_FILE [file join $root rtl card ${entity}.sv]
set_global_assignment -name PROJECT_OUTPUT_DIRECTORY reports
set_global_assignment -name NUM_PARALLEL_PROCESSORS 2
export_assignments
execute_module -tool map
project_close
