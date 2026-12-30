# SPDX-License-Identifier: GPL-3.0-or-later
# Timing summary of a fitted synth/pro2_card_area.tcl "timing" project, for
# every corner. Run in the folder of that project:
#
#   quartus_sta -t <repository>/synth/pro2_card_timing_report.tcl
#
# Prints, per corner, the worst slack of setup, hold, recovery, removal and
# minimum pulse width (totals are in the .sta.rpt of the fit), then the worst
# setup slack per pair of card blocks in the slow 100 C corner.
package require ::quartus::project
project_open sb_pro2_card_area
create_timing_netlist
read_sdc
update_timing_netlist

proc block_of {name} {
    set parts [split $name |]
    set keep {}
    foreach part $parts {
        if {[string match *:* $part]} { lappend keep [lindex [split $part :] 1] } else { break }
        if {[llength $keep] == 2} { break }
    }
    if {[llength $keep] == 0} { return top }
    return [join $keep /]
}

foreach corner [get_available_operating_conditions] {
    set_operating_conditions $corner
    update_timing_netlist
    foreach kind {setup hold recovery removal} {
        set slack ""
        foreach_in_collection path [get_timing_paths -$kind -npaths 1] { set slack [get_path_info $path -slack] }
        puts "CORNER $corner $kind: worst slack $slack"
    }
    set mpw [report_min_pulse_width -nworst 1 -panel_name "$corner mpw"]
    puts "CORNER $corner mpw: [lindex $mpw 1]"
}

set_operating_conditions [lindex [get_available_operating_conditions] 0]
update_timing_netlist
array set worst {}
foreach_in_collection path [get_timing_paths -setup -npaths 20000 -nworst 1] {
    set from [block_of [get_node_info -name [get_path_info $path -from]]]
    set to [block_of [get_node_info -name [get_path_info $path -to]]]
    set slack [get_path_info $path -slack]
    set key "$from -> $to"
    if {![info exists worst($key)] || $slack < $worst($key)} { set worst($key) $slack }
}
foreach key [lsort [array names worst]] { lappend rows [list $worst($key) $key] }
foreach row [lsort -real -index 0 $rows] { puts "BLOCKS [lindex $row 0] | [lindex $row 1]" }

project_close
