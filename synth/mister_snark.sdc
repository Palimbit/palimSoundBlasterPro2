# SPDX-License-Identifier: GPL-3.0-or-later
# Only the first bit synchronizer stage is asynchronous. Bundled payloads are
# held stable until the return acknowledgement; constrain their physical delay.
set_false_path -to [get_registers {*|sound|*|request_sync[0] *|sound|*|ack_sync[0]}]
set_false_path -to [get_registers {*|sound|configuration_meta[*] *|sound|irq_sync[0] *|sound|dma_sync[0] *|sound|fault_sync[0]}]
# Compact PCM volume: only the first synchronizer stage is asynchronous.
# Inter-stage and volume-to-PCM paths remain timed. Reference builds prune it.
set_false_path -to [get_registers {*|sound|volume_meta[*]}]
# Quartus Lite21.1 uses the SDC max/min form (no -datapath_only switch).
# Data cannot change again until the return handshake; remove the unrelated
# inter-clock hold edge, while retaining a finite, routed maximum-delay bound.
set_max_delay 20.0 -from [get_registers {*|sound|*|held_request[*]}] -to [get_registers {*|sound|*|dst_data[*]}]
set_min_delay 0.0 -from [get_registers {*|sound|*|held_request[*]}] -to [get_registers {*|sound|*|dst_data[*]}]
set_max_delay 20.0 -from [get_registers {*|sound|*|held_response[*]}] -to [get_registers {*|sound|*|src_response[*]}]
set_min_delay 0.0 -from [get_registers {*|sound|*|held_response[*]}] -to [get_registers {*|sound|*|src_response[*]}]
# The loader adds an asynchronous assertion source to the host's existing
# reset-release chains. Their shift-in 1 is released locally after two edges.
# Only these five two-flop reset synchronizers receive the exception: their
# async clear is intentional, and all downstream functional paths stay timed.
set_false_path -from [get_registers {*|sound|loader|machine_hold}] -to [get_registers {*|system|fast_lowram_path.route|release_sync[*] *|system|cpu_buffer|control_release[*] *|system|fast_lowram_path.ram|memory_bridge|src_release[*] *|system|crossing|src_release[*] *|system|fast_lowram_path.ram|release_sync[*]}]
# JT8051 and its functional IRAM/MOVX read registers sample on the SAME cen.
# At 50 MHz the 12 MHz accumulator leaves at least three idle clock edges.
# Use only a conservative two-cycle setup, restoring the original hold edge.
# Clear sequencer, bridge, firmware loader, audio, reset and all external inputs
# remain single-cycle. IRAM clear occurs only while the MCU is held in reset.
set sb_mcu_tick_registers [get_registers {*|sound|card|mcu|cpu|* *|sound|card|mcu|memory|storage* *|sound|card|mcu|memory|q[*] *|sound|card|mcu|xread_q[*]}]
set_multicycle_path -setup -end 2 -from $sb_mcu_tick_registers -to $sb_mcu_tick_registers
set_multicycle_path -hold -end 1 -from $sb_mcu_tick_registers -to $sb_mcu_tick_registers
