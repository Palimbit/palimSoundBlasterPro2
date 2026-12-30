# SPDX-License-Identifier: GPL-3.0-or-later
# Analysis & Synthesis of the Sound Blaster Pro 2 FM adapter over the prepared
# OPL3 stage (tools/prepare_opl3.py).
# quartus_sh -t synth/pro_opl3_area.tcl cv|civ   (run in an empty build folder)
package require ::quartus::project
package require ::quartus::flow
set root [file normalize [file join [file dirname [info script]] ..]]
set stage [file join $root build opl3-deps opl3]
set target [lindex $quartus(args) 0]
if {$target eq "cv"} {
    set family "Cyclone V"
    set device 5CSEBA6U23I7
} elseif {$target eq "civ"} {
    set family "Cyclone IV E"
    set device EP4CE55F23C8
} else { error "Choose cv or civ" }
project_new sb_pro_opl3_area -overwrite
set_global_assignment -name FAMILY $family
set_global_assignment -name DEVICE $device
set_global_assignment -name TOP_LEVEL_ENTITY sb_pro_opl3
# The package first; the rest in the order of config/opl3-dependency.json.
foreach name {opl3_pkg edge_detector mem_simple_dual_port mem_simple_dual_port_async_read
    mem_multi_bank mem_multi_bank_reset pipeline_sr calc_envelope_shift calc_phase_inc
    calc_rhythm_phase envelope_generator ksl_add_rom operator opl3_exp_lut opl3_log_sine_lut
    phase_generator tremolo vibrato channels control_operators dac_prep} {
    set_global_assignment -name SYSTEMVERILOG_FILE [file join $stage ${name}.sv]
}
set_global_assignment -name SYSTEMVERILOG_FILE [file join $root rtl opl adlib pcs86_adlib_timers.sv]
set_global_assignment -name SYSTEMVERILOG_FILE [file join $root rtl opl sb_pro_opl3.sv]
set_global_assignment -name PROJECT_OUTPUT_DIRECTORY reports
set_global_assignment -name NUM_PARALLEL_PROCESSORS 2
export_assignments
execute_module -tool map
project_close
