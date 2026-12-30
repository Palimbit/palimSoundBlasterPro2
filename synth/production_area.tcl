# SPDX-License-Identifier: GPL-3.0-or-later
package require ::quartus::project
package require ::quartus::flow
set root [file normalize [file join [file dirname [info script]] ..]]
set target [lindex $quartus(args) 0]
set top [lindex $quartus(args) 1]
set economy [lindex $quartus(args) 2]
set compact [lindex $quartus(args) 3]
if {$compact eq ""} {set compact 0}
if {$target eq "cv"} {set family "Cyclone V";set device 5CSEBA6U23I7
} elseif {$target eq "civ"} {set family "Cyclone IV E";set device EP4CE55F23C8
} else {error "choose cv/civ"}
project_new sb_production_area -overwrite
set_global_assignment -name FAMILY $family
set_global_assignment -name DEVICE $device
set_global_assignment -name TOP_LEVEL_ENTITY $top
set_global_assignment -name SEARCH_PATH [pwd]
set_global_assignment -name SEARCH_PATH [file join $root rtl analog]
set_parameter -name CLOCK_HZ 50000000
if {$top eq "sb_card_production"} {
    set_parameter -name ECONOMY $economy
    set_parameter -name COMPACT_PCM $compact
    set_parameter -name INTEL_RAM 1
    set_parameter -name DEVICE_FAMILY $family
    foreach name {jt8051 jt8051_ctrl jt8051_regs jt8051_alu jt8051_periph jt8051_serial} {
        set_global_assignment -name VERILOG_FILE [file join $root reference jtcores modules jt8051 hdl ${name}.v]
    }
    foreach name {sb_card_production sb_card_mcu sb_card_bridge sb_gameport} {
        set_global_assignment -name SYSTEMVERILOG_FILE [file join $root rtl card ${name}.sv]
    }
    foreach name {sb_firmware_store sb_mcu_iram} {
        set_global_assignment -name SYSTEMVERILOG_FILE [file join $root rtl mcu ${name}.sv]
    }
}
foreach name {sb_audio_pcm sb_pcm_output sb_audio_chain sb_audio_economy sb_audio_output sb_audio_output_serial sb_audio_mac_pipeline sb_audio_pipelined_sources sb_audio_fine_sources sb_audio_fast_aperture sb_audio_frame_sum sb_audio_decimator sb_audio_decimator_serial sb_audio_normalize} {
    set_global_assignment -name SYSTEMVERILOG_FILE [file join $root rtl analog ${name}.sv]
}
set_global_assignment -name PROJECT_OUTPUT_DIRECTORY reports
set_global_assignment -name NUM_PARALLEL_PROCESSORS 2
export_assignments
execute_module -tool map
project_close
