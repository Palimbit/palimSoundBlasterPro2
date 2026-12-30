# SPDX-License-Identifier: GPL-3.0-or-later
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
project_new sb_opl_area -overwrite
set_global_assignment -name FAMILY $family
set_global_assignment -name DEVICE $device
set_global_assignment -name TOP_LEVEL_ENTITY sb_card_opl_system
set_global_assignment -name SEARCH_PATH [pwd]
set handle [open external-sources.txt r]
set external [split [read $handle] "\n"]
close $handle
foreach source $external {
    if {[string trim $source] ne ""} {
        set_global_assignment -name SYSTEMVERILOG_FILE [file normalize $source]
    }
}
foreach name {jt8051 jt8051_ctrl jt8051_regs jt8051_alu jt8051_periph jt8051_serial} {
    set_global_assignment -name VERILOG_FILE [file join $root reference jtcores modules jt8051 hdl ${name}.v]
}
set_global_assignment -name SYSTEMVERILOG_FILE [file join $root reference saa1099 saa1099.sv]
foreach folder {card opl} {
    foreach source [glob [file join $root rtl $folder *.sv]] {
        set_global_assignment -name SYSTEMVERILOG_FILE $source
    }
}
set_global_assignment -name SYSTEMVERILOG_FILE [file join $root rtl mcu sb_mcu_iram.sv]
set_global_assignment -name SYSTEMVERILOG_FILE [file join $root rtl sb_dsp.sv]
set_global_assignment -name PROJECT_OUTPUT_DIRECTORY reports
set_global_assignment -name NUM_PARALLEL_PROCESSORS 2
if {$target eq "civ"} {
    # Keep the external HDL intact. These three state banks otherwise infer
    # dual-clock RAM with warning 276027 in this combined Cyclone IV design.
    foreach bank {operator_out_mem phase_acc_mem feedback_mem} {
        set_instance_assignment -name RAMSTYLE_ATTRIBUTE logic -to "*${bank}*|ram"
    }
}
export_assignments
execute_module -tool map
project_close
