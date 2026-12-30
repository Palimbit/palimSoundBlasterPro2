# SPDX-License-Identifier: GPL-3.0-or-later
package require ::quartus::project
package require ::quartus::flow
set root [file normalize [file join [file dirname [info script]] ..]]
set target [lindex $quartus(args) 0]
set banks [lindex $quartus(args) 1]
if {$target eq "cv"} {
    set family "Cyclone V"
    set device 5CSEBA6U23I7
} elseif {$target eq "civ55"} {
    set family "Cyclone IV E"
    set device EP4CE55F23C8
} else {error "choose cv or civ55"}
if {$banks != 1 && $banks != 2} {error "choose 1 or 2 banks"}
project_new sb_firmware_store_area -overwrite
set_global_assignment -name FAMILY $family
set_global_assignment -name DEVICE $device
set_global_assignment -name TOP_LEVEL_ENTITY sb_firmware_store
set_parameter -name BANKS $banks
set_parameter -name INTEL_RAM 1
set_parameter -name DEVICE_FAMILY $family
set_global_assignment -name SYSTEMVERILOG_FILE [file join $root rtl mcu sb_firmware_store.sv]
set_global_assignment -name PROJECT_OUTPUT_DIRECTORY reports
set_global_assignment -name NUM_PARALLEL_PROCESSORS 2
export_assignments
execute_module -tool map
project_close
