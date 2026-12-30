# SPDX-License-Identifier: GPL-3.0-or-later
# Multicycle constraints for the Sound Blaster Pro 2 card (sb_pro2_card).
# Source this file from an SDC after create_clock, then call
#
#   sb_pro2_card_multicycle <prefix> <clock_hz>
#
# <prefix> is the hierarchy up to and including the card instance, with its
# trailing "|" (empty when the card is the top level), e.g.
# "*|sb_pro2_card:sound|". <clock_hz> is the card's CLOCK_HZ parameter.
# The reasoning, and what is deliberately left single-cycle, is in
# docs/pro2/card-timing.md. Every register named here is updated only on its
# block's clock enable, or loaded with a constant while that enable is held
# low; nothing that is updated on other clocks is included.
proc sb_pro2_card_multicycle {prefix clock_hz} {
    # DSP microcontroller: 12 MHz enable from sb_card_mcu. Two enable pulses
    # are at least floor(clock_hz/12 MHz) clocks apart.
    set mcu_cycles [expr {$clock_hz / 12000000}]
    if {$mcu_cycles < 2} { error "sb_pro2_card_multicycle: CLOCK_HZ below 24 MHz" }
    set dsp "${prefix}sb_card_mcu:dsp|"
    set mcu [get_registers -nowarn [list \
        "${dsp}jt8051:cpu|*" \
        "${dsp}sb_mcu_iram:memory|*storage*" \
        "${dsp}sb_mcu_iram:memory|read*" \
        "${dsp}xread_q*"]]
    # Program memory input registers: clock enable is the 12 MHz enable while
    # the microcontroller runs, image loading otherwise (microcontroller held
    # in reset, ROM byte forced to FFh).
    set rom [get_registers -nowarn "${prefix}sb_firmware_store:firmware|altsyncram:*"]
    if {[get_collection_size $mcu] == 0} { error "sb_pro2_card_multicycle: no DSP registers under $prefix" }
    if {[get_collection_size $rom] == 0} { error "sb_pro2_card_multicycle: no program memory under $prefix" }
    set_multicycle_path -setup -from $mcu -to $mcu $mcu_cycles
    set_multicycle_path -hold  -from $mcu -to $mcu [expr {$mcu_cycles - 1}]
    set_multicycle_path -setup -from $mcu -to $rom $mcu_cycles
    set_multicycle_path -hold  -from $mcu -to $rom [expr {$mcu_cycles - 1}]
    set_multicycle_path -setup -from $rom -to $mcu $mcu_cycles
    set_multicycle_path -hold  -from $rom -to $mcu [expr {$mcu_cycles - 1}]
    # FM: registers of the slot counter, the operator and the output
    # accumulator advance only on the operator enable, one pulse every four
    # 3.58 MHz chip clocks; two pulses are always at least two clocks apart.
    set fm "${prefix}sb_pro_opl2:fm|jtopl2:chip|jtopl:u_base|"
    set opl [get_registers -nowarn [list \
        "${fm}jtopl_mmr:u_mmr|jtopl_reg:u_reg|jtopl_slot_cnt:u_slot_cnt|*" \
        "${fm}jtopl_op:u_op|*" \
        "${fm}jtopl_acc:u_acc|jtopl_single_acc:u_acc|*"]]
    if {[get_collection_size $opl] == 0} { error "sb_pro2_card_multicycle: no FM registers under $prefix" }
    set_multicycle_path -setup -from $opl -to $opl 2
    set_multicycle_path -hold  -from $opl -to $opl 1
    return [list mcu [get_collection_size $mcu] rom [get_collection_size $rom] \
        opl [get_collection_size $opl] mcu_cycles $mcu_cycles]
}
