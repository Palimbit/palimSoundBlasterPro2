# SPDX-License-Identifier: GPL-3.0-or-later
# Analysis & Synthesis of the whole Sound Blaster Pro 2 composition. Needs the
# generated JT8051 microcode in the working folder (tools/prepare_mcu.py, then
# tools/repack_jt8051_ucode.py: jt8051.vh, jt8051_param.vh, jt8051_packed.uc). The
# FM is JTOPL2, bundled in rtl/jtopl. No firmware input.
#
# quartus_sh -t synth/pro2_card_area.tcl cv|civ [timing MHz]
#   (run in a folder holding the microcode)
#
# With "timing MHz" (Cyclone V only) the card is also fitted alone, every port
# a virtual pin, with one clock of that frequency, and timed by the Timing
# Analyzer. This is an estimate for the card in isolation: no host core, no
# real pins, no MiSTer framework. The clock-enable multicycle constraints of
# synth/sb_pro2_card_constraints.tcl are applied (docs/pro2/card-timing.md).
package require ::quartus::project
package require ::quartus::flow
set root [file normalize [file join [file dirname [info script]] ..]]
set target [lindex $quartus(args) 0]
set mode [lindex $quartus(args) 1]
set mhz [lindex $quartus(args) 2]
if {$target eq "cv"} {
    set family "Cyclone V"
    set device 5CSEBA6U23I7
} elseif {$target eq "civ"} {
    set family "Cyclone IV E"
    set device EP4CE55F23C8
} else { error "Choose cv or civ" }
project_new sb_pro2_card_area -overwrite
set_global_assignment -name FAMILY $family
set_global_assignment -name DEVICE $device
set_global_assignment -name TOP_LEVEL_ENTITY sb_pro2_card
set_parameter -name DEVICE_FAMILY $family
set_global_assignment -name SEARCH_PATH [pwd]
foreach name {jt8051 jt8051_ctrl jt8051_regs jt8051_alu jt8051_periph jt8051_serial} {
    set_global_assignment -name VERILOG_FILE [file join $root reference jtcores modules jt8051 hdl ${name}.v]
}
foreach path [lsort [glob [file join $root rtl jtopl jtopl*.v]]] {
    set_global_assignment -name VERILOG_FILE $path
}
foreach path {rtl/mcu/sb_firmware_store.sv rtl/mcu/sb_mcu_iram.sv rtl/card/sb_card_bridge.sv
    rtl/card/sb_card_mcu.sv rtl/card/sb_pro_mixer.sv rtl/card/sb_pro_stereo.sv rtl/card/sb_gameport.sv
    rtl/opl/sb_pro_opl2.sv rtl/card/sb_pro2_audio.sv rtl/card/sb_pro2_card.sv} {
    set_global_assignment -name SYSTEMVERILOG_FILE [file join $root $path]
}
set_global_assignment -name PROJECT_OUTPUT_DIRECTORY reports
set_global_assignment -name NUM_PARALLEL_PROCESSORS 2
if {$mode eq "timing"} {
    if {$target ne "cv"} { error "timing runs on cv only" }
    set hz [expr {int($mhz*1000000)}]
    set_parameter -name CLOCK_HZ $hz
    set_instance_assignment -name VIRTUAL_PIN ON -to *
    set_instance_assignment -name VIRTUAL_PIN OFF -to clk
    set period [format %.3f [expr {1000.0/$mhz}]]
    set sdc [open sb_pro2_card_timing.sdc w]
    puts $sdc "create_clock -name clk -period $period \[get_ports clk\]"
    puts $sdc "derive_clock_uncertainty"
    puts $sdc "source \{[file join $root synth sb_pro2_card_constraints.tcl]\}"
    puts $sdc "post_message -type info \"sb_pro2_card_multicycle: \[sb_pro2_card_multicycle {} $hz\]\""
    close $sdc
    set_global_assignment -name SDC_FILE sb_pro2_card_timing.sdc
    export_assignments
    execute_module -tool map
    execute_module -tool fit
    execute_module -tool sta
} else {
    export_assignments
    execute_module -tool map
}
project_close
