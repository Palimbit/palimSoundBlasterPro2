# SPDX-License-Identifier: GPL-3.0-or-later
package require ::quartus::project
package require ::quartus::flow
set root [file normalize [file join [file dirname [info script]] ..]]
set target [lindex $quartus(args) 0]
if {$target eq "cv"} {set family "Cyclone V";set device 5CSEBA6U23I7
} elseif {$target eq "civ"} {set family "Cyclone IV E";set device EP4CE55F23C8
} else {error "choose cv or civ"}
project_new sb_audio_chain_area -overwrite
set_global_assignment -name FAMILY $family
set_global_assignment -name DEVICE $device
set_global_assignment -name TOP_LEVEL_ENTITY sb_audio_chain
set_parameter -name CLOCK_HZ [lindex $quartus(args) 1]
set_parameter -name GRID_HZ 384000
set_parameter -name PCM_HZ 48000
foreach stem {sb_audio_chain sb_audio_output sb_audio_fine_sources sb_audio_fast_aperture sb_audio_frame_sum sb_audio_decimator sb_audio_normalize} {
    set_global_assignment -name SYSTEMVERILOG_FILE [file join $root rtl analog ${stem}.sv]
}
set_global_assignment -name SEARCH_PATH [file join $root rtl analog]
set_global_assignment -name PROJECT_OUTPUT_DIRECTORY reports
set_global_assignment -name NUM_PARALLEL_PROCESSORS 2
export_assignments
execute_module -tool map
project_close
