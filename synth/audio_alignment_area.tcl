# SPDX-License-Identifier: GPL-3.0-or-later
package require ::quartus::project
package require ::quartus::flow
set root [file normalize [file join [file dirname [info script]] ..]]
set target [lindex $quartus(args) 0]
set mode [lindex $quartus(args) 1]
if {$target eq "cv"} {set family "Cyclone V";set device 5CSEBA6U23I7
} elseif {$target eq "civ"} {set family "Cyclone IV E";set device EP4CE55F23C8
} else {error "choose cv or civ"}
if {$mode eq "opl"} {set top sb_opl_prefilter
} elseif {$mode eq "join"} {set top sb_audio_frame_sum
} else {error "choose opl or join"}
project_new sb_audio_alignment_area -overwrite
set_global_assignment -name FAMILY $family
set_global_assignment -name DEVICE $device
set_global_assignment -name TOP_LEVEL_ENTITY $top
if {$mode eq "opl"} {
    set_parameter -name CLOCK_HZ [lindex $quartus(args) 2]
    set_parameter -name OUTPUT_HZ [lindex $quartus(args) 3]
    set_global_assignment -name SYSTEMVERILOG_FILE [file join $root rtl analog sb_audio_fast_aperture.sv]
    set_global_assignment -name SYSTEMVERILOG_FILE [file join $root rtl analog sb_opl_prefilter.sv]
} else {
    set_parameter -name TAG_BITS 32
    set_global_assignment -name SYSTEMVERILOG_FILE [file join $root rtl analog sb_audio_frame_sum.sv]
}
set_global_assignment -name SEARCH_PATH [file join $root rtl analog]
set_global_assignment -name PROJECT_OUTPUT_DIRECTORY reports
set_global_assignment -name NUM_PARALLEL_PROCESSORS 2
export_assignments
execute_module -tool map
project_close
