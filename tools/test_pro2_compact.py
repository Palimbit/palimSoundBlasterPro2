#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 rtzor (Palimbit).
"""The small Pro 2 card beside sb_pro2_card, both on the real DSP program.

    python tools/test_pro2_compact.py --output DIRECTORY --firmware IMAGE --peripherals DIRECTORY
        --reference DIRECTORY --jtopl DIRECTORY [--only NAME] [--mutants] [--iverilog iverilog]
        [--vvp vvp] [--prefix "COMMAND ..."]

--firmware is the 4096-byte DSP 3.02 image (binary, or one hexadecimal byte a
line); --peripherals a checkout of palimPCPeripherals with palim_mcs51;
--reference a checkout of the JT8051 core with its generated microcode
(hdl/, generated/); --jtopl the hdl directory of a JTOPL2 with the COMPACT
parameter. None of them belongs to this repository and the image is never
copied into it.

tests/sb_pro2_compact_tb.sv runs sb_pro2_compact_card and sb_pro2_card behind
the same host script. What the two hosts saw has to be the same in value and
order: bytes read from the DSP and from every port, the port map, the two
DAC channels after the stereo switch, the speaker switch, DMA bytes taken
and given, interrupts, and the output levels with the FM silent. The FM
output is compared by its largest value (3 %): the two chips leave reset at
different times. Then the values the documents give are checked on the
small card alone (docs/pro2). --mutants changes the new RTL, one change a
run, and every change has to be refused. Functional simulation only.
"""
import argparse
import math
import shlex
import subprocess
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def W(v):
    return [1 << 28 | v]


def R(n=1):
    return [2 << 28] * n


def wait(us):
    return [3 << 28 | us]


def P(port, v):
    return [4 << 28 | port << 8 | v]


def I(port):
    return [8 << 28 | port << 8]


def irqs(n):
    return [7 << 28 | n]


LEVEL = [9 << 28]


def peak(us):
    return [10 << 28 | us]


def dma(first, step=1):
    return [11 << 28 | step << 8 | first]


def M(port):
    return [12 << 28 | port << 8]


def reset():
    return P(0x226, 1) + wait(100) + P(0x226, 0) + R()


def cmd(*b):
    return sum((W(x) for x in b), [])


def mix(index, value):
    return P(0x224, index) + P(0x225, value)


def fm(index, value, port=0x388):
    return P(port, index) + wait(4) + P(port + 1, value) + wait(24)


def level(v):
    return wait(200) + LEVEL


# The model of the FM chip keeps its feedback registers through reset, unknown at power-on in a simulator.
FEEDBACK = sum(([4 << 28 | 0x388 << 8 | r, 3 << 28 | 4, 4 << 28 | 0x389 << 8, 3 << 28 | 24] for r in range(0xc0, 0xc9)), [])


FM_PAIRS = (0x388, 0x220, 0x222, 0x228, 0x38a)
MIXER = (0x04, 0x0a, 0x0c, 0x0e, 0x22, 0x26, 0x28, 0x2e)
TONE = (fm(0x01, 0x20) + fm(0x20, 0x01) + fm(0x23, 0x01) + fm(0x40, 0x10) + fm(0x43, 0x00) + fm(0x60, 0xf0)
        + fm(0x63, 0xf0) + fm(0x80, 0x77) + fm(0x83, 0x77) + fm(0xc0, 0x06) + fm(0xa0, 0x44) + fm(0xb0, 0x32))
CLEAR = sum((fm(r, 0) for r in list(range(0x20, 0x36)) + list(range(0x40, 0x56)) + list(range(0x60, 0x76))
             + list(range(0x80, 0x96)) + list(range(0xa0, 0xa9)) + list(range(0xb0, 0xb9)) + list(range(0xc0, 0xc9))
             + [1, 8, 0xbd]), [])


def timer(port):
    return (fm(4, 0x60, port) + fm(4, 0x80, port) + I(port) + fm(2, 0xff, port) + fm(4, 0x21, port) + wait(300) + I(port)
            + fm(4, 0x60, port) + fm(4, 0x80, port) + I(port))


SCRIPTS = {
    'detect': sum((M(p) for p in list(range(0x200, 0x208)) + list(range(0x220, 0x234)) + list(range(0x386, 0x38e))), [])
    + I(0x22c) + I(0x22e) + reset() + cmd(0xE1) + R(2)
    + sum((I(p) + I(p + 1) for p in FM_PAIRS), []) + sum((timer(p) for p in FM_PAIRS), [])
    + sum((P(0x224, i) + I(0x225) for i in range(0x40)), []) + I(0x224)
    + cmd(0xE0, 0x55) + R() + cmd(0xE4, 0x3C, 0xE8) + R() + cmd(0xD8) + R() + cmd(0xD1) + wait(200) + cmd(0xD8) + R()
    + cmd(0xD3) + wait(200) + cmd(0xD8) + R() + cmd(0xF2) + irqs(1) + wait(300) + I(0x22e) + reset() + cmd(0xE1) + R(2),
    'mixer': sum((mix(i, v) + sum((P(0x224, j) + I(0x225) for j in MIXER), []) for v in (0xff, 0x00, 0xaa, 0x55)
                  for i in MIXER), [])
    + sum((mix(i, 0xff) for i in MIXER), []) + mix(0x01, 0x00) + mix(0x80, 0x00) + mix(0x24, 0xff) + mix(0x0f, 0xff)
    + sum((P(0x224, j) + I(0x225) for j in range(0x40)), []) + P(0x226, 1) + wait(50) + P(0x226, 0) + wait(300)
    + sum((P(0x224, j) + I(0x225) for j in MIXER), []) + mix(0x00, 0x5a) + I(0x224)
    + sum((P(0x224, j) + I(0x225) for j in range(0x40)), []) + P(0x224, 0x22) + P(0x225, 0x66) + P(0x224, 0x04) + I(0x225)
    + P(0x224, 0x22) + I(0x225),
    'direct': reset() + cmd(0xD1) + sum((cmd(0x10, v) + level(v) for v in (0x00, 0x40, 0x80, 0xC1, 0xFF, 0x7E, 0x01)), [])
    + sum((mix(0x04, v << 5 | (7 - v) << 1) + mix(0x22, 0xee) + cmd(0x10, 0xF0) + level(0) + cmd(0x10, 0x13) + level(0)
           for v in range(8)), [])
    + sum((mix(0x04, 0xee) + mix(0x22, (7 - v) << 5 | v << 1) + cmd(0x10, 0xE5) + level(0) + cmd(0x10, 0x08) + level(0)
           for v in range(8)), [])
    + mix(0x04, 0x46) + mix(0x22, 0xa2) + cmd(0x10, 0xD0) + level(0)
    + cmd(0xD3) + level(0) + cmd(0xD1) + level(0) + [5 << 28 | 0x9C] + cmd(0x20) + R() + [5 << 28 | 0x21] + cmd(0x20) + R()
    + cmd(0xD3) + wait(100),
    'single': reset() + dma(0x10, 3) + cmd(0xD1, 0x40, 0xD3, 0x14, 0x1F, 0x00) + irqs(1) + wait(200)
    + cmd(0x40, 0xA5, 0x14, 0x07, 0x00) + irqs(2) + wait(200) + cmd(0x40, 0x06, 0x14, 0x03, 0x00) + irqs(3) + wait(300)
    + cmd(0x14, 0x00, 0x00) + irqs(4) + wait(300) + I(0x22e),
    'auto': reset() + dma(0x80, 0x55) + cmd(0xD1, 0x40, 0xD3, 0x48, 0x0F, 0x00, 0x1C) + irqs(2) + cmd(0xD0) + wait(400)
    + cmd(0xD4) + irqs(4) + cmd(0xDA) + irqs(5) + wait(1500) + cmd(0xE1) + R(2),
    'highspeed': reset() + dma(0x01, 0x11) + cmd(0xD1, 0x40, 0xEA, 0x48, 0x1F, 0x00, 0x91) + irqs(1) + wait(300)
    + cmd(0x48, 0x0B, 0x00, 0x90) + irqs(4) + reset() + cmd(0xE1) + R(2),
    'stereo': reset() + cmd(0xD1) + mix(0x0e, 0x02) + dma(0x80, 0) + cmd(0x14, 0x00, 0x00) + irqs(1) + wait(200)
    + cmd(0x40, 0xEA) + mix(0x0e, 0x22) + dma(0x21, 0x0d) + cmd(0x48, 0x07, 0x00, 0x91) + irqs(2) + wait(300)
    + dma(0x55, 0) + cmd(0x48, 0x03, 0x00, 0x91) + irqs(3) + wait(300)
    + mix(0x04, 0xea) + mix(0x22, 0xee) + dma(0xc0, 0x90) + cmd(0x48, 0x02, 0x00, 0x91) + irqs(4) + wait(300) + LEVEL
    + dma(0x30, 0x41) + cmd(0x48, 0x01, 0x00, 0x91) + irqs(5) + wait(300) + LEVEL
    + mix(0x0e, 0x22) + dma(0x11, 0x22) + cmd(0x48, 0x03, 0x00, 0x91) + irqs(6) + wait(300)
    + mix(0x00, 0x00) + cmd(0x10, 0x9a) + wait(200) + LEVEL,
    'fm': CLEAR + mix(0x26, 0xee) + mix(0x22, 0xee) + peak(3000) + TONE + wait(3000) + peak(6000)
    + mix(0x26, 0xe6) + wait(200) + peak(6000) + mix(0x26, 0x4e) + mix(0x22, 0xce) + wait(200) + peak(6000)
    + mix(0x26, 0xee) + mix(0x22, 0x0e) + wait(200) + peak(6000)
    + mix(0x22, 0xee) + reset() + cmd(0xD3) + wait(200) + peak(6000) + cmd(0xD1, 0x10, 0xff) + wait(200) + peak(6000)
    + cmd(0x10, 0x80) + fm(0xb0, 0x12) + fm(0x80, 0xff, 0x228) + fm(0x83, 0xff, 0x222) + wait(30000) + peak(3000),
    'record': reset() + [5 << 28 | 0x6B, 13 << 28 | 1] + cmd(0x40, 0xD3, 0x24, 0x07, 0x00) + irqs(1) + wait(200)
    + [13 << 28 | 0] + dma(0x40, 0x13) + cmd(0x17, 0x0B, 0x00) + irqs(2) + wait(200) + cmd(0x75, 0x07, 0x00) + irqs(3)
    + wait(200) + cmd(0x80, 0x20, 0x00) + irqs(4) + wait(200),
}
# The small card with no DSP program: the microcontroller stays in reset.
EMPTY = (I(0x22c) + I(0x22e) + I(0x22a) + P(0x226, 1) + wait(100) + P(0x226, 0) + wait(300) + I(0x22c) + I(0x22e)
         + P(0x22c, 0xE1) + wait(300) + I(0x22e) + P(0x224, 0x22) + I(0x225) + mix(0x22, 0x66) + I(0x225) + timer(0x388) + LEVEL)

GAIN_DB = (-46, -24, -20, -16, -12, -8, -4, 0)

# New RTL: (file, old, new).
CARD, LEVELS, OPL = 'rtl/card/sb_pro2_compact_card.sv', 'rtl/card/sb_pro2_levels.sv', 'rtl/opl/sb_pro_opl2.sv'
MUTANTS = [
    ('program address', CARD, 'program_valid ? rom_addr[11:0] : program_addr', 'program_valid ? {rom_addr[11:1],1\'b0} : program_addr'),
    ('program written late', CARD, 'if(program_write && !program_valid)', 'if(program_write && program_valid)'),
    ('runs with no program', CARD, 'wire card_on=reset_n && program_valid;', 'wire card_on=reset_n;'),
    ('machine cycle 2 MHz', CARD, "phase<=phase+PW'(1000000)-PW'(CLOCK_HZ);", "phase<=phase+PW'(1000000)-PW'(CLOCK_HZ/2);"),
    ('machine cycle step', CARD, "else phase<=phase+PW'(1000000);", "else phase<=phase+PW'(1010000);"),
    ('cycle runs in reset', CARD, 'if(mcu_reset)phase<=0;', "if(1'b0)phase<=0;"),
    ('read strobe is a level', CARD, 'assign movx_read=bus_rd && !rd_q;', 'assign movx_read=bus_rd;'),
    ('write strobe is a level', CARD, 'assign movx_write=bus_wr && !wr_q;', 'assign movx_write=bus_wr;'),
    ('read strobe at the end', CARD, 'assign movx_read=bus_rd && !rd_q;', 'assign movx_read=!bus_rd && rd_q;'),
    ('byte not held', CARD, 'movx_read ? to_dsp : read_q', 'to_dsp'),
    ('held byte not taken', CARD, 'if(movx_read)read_q<=to_dsp;', 'if(movx_write)read_q<=to_dsp;'),
    ('P0 without the bus', CARD, '.p0_i(bus_rd ? (movx_read ? to_dsp : read_q) : p0)', '.p0_i(p0)'),
    ('P1 never the converter', CARD, "!p2[4] ? adc_sample : 8'hff", "8'hff"),
    ('P1 always the converter', CARD, "!p2[4] ? adc_sample : 8'hff", 'adc_sample'),
    ('P2 pins without the latch', CARD, '.p2_i(p2_card & p2)', '.p2_i(p2_card)'),
    ('P2 pins without the card', CARD, '.p2_i(p2_card & p2)', '.p2_i(p2)'),
    ('P1 pins without the latch', CARD, '.p1_i(p1_card & p1)', '.p1_i(p1_card)'),
    ('WR and RD to the card', CARD, "wire [7:0] p3=p3_o | 8'hc0;", "wire [7:0] p3=p3_o & 8'hdf;"),
    ('T0 stuck', CARD, "wire [7:0] p3=p3_o | 8'hc0;", "wire [7:0] p3=p3_o | 8'hd0;"),
    ('bridge always on', CARD, '.clk(clk),.reset_n(card_on),.enabled(1\'b1),.io_base(io_base)', '.clk(clk),.reset_n(1\'b1),.enabled(1\'b1),.io_base(io_base)'),
    ('speaker switch ignored', CARD, '.voice_mute(p2[0] || !card_on)', '.voice_mute(!card_on)'),
    ('speaker switch inverted', CARD, '.voice_mute(p2[0] || !card_on)', '.voice_mute(!p2[0] || !card_on)'),
    ('switch request from T0', CARD, '.sample_request(p3[5])', '.sample_request(p3[4])'),
    ('switch never restarts', CARD, '.restart(mixer_reset || output_written)', '.restart(mixer_reset)'),
    ('switch misses mixer reset', CARD, '.restart(mixer_reset || output_written)', '.restart(output_written)'),
    ('switch byte strobe', CARD, '.byte_taken(movx_read)', '.byte_taken(movx_write)'),
    ('right first', CARD, '.first_left(STEREO_FIRST_LEFT)', '.first_left(!STEREO_FIRST_LEFT)'),
    ('channels crossed', CARD, '.left(dac_left),.right(dac_right)', '.left(dac_right),.right(dac_left)'),
    ('mixer read lost', CARD, 'mixer_selected ? mixer_data : fm_selected', 'mixer_selected ? fm_data : fm_selected'),
    ('FM read lost', CARD, 'fm_selected ? fm_data : 8\'hff', 'fm_selected ? 8\'h00 : 8\'hff'),
    ('DSP read lost', CARD, 'dsp_selected ? dsp_data :', 'dsp_selected ? mixer_data :'),
    ('map without the mixer', CARD, 'dsp_selected || mixer_selected || fm_selected', 'dsp_selected || fm_selected'),
    ('map without the FM', CARD, 'dsp_selected || mixer_selected || fm_selected', 'dsp_selected || mixer_selected'),
    ('FM level swapped', CARD, '.voice_volume(voice_volume),.fm_volume(fm_volume),.master_volume(master_volume),\n        .voice_out_left',
     '.voice_volume(fm_volume),.fm_volume(voice_volume),.master_volume(master_volume),\n        .voice_out_left'),
    ('mixer reset by the DSP reset', CARD, '.clk(clk),.reset_n(reset_n),.enabled(1\'b1),\n        .io_base(io_base),.io_addr(io_addr),.io_read(io_read),.io_write(io_write),.io_wdata(io_wdata),\n        .io_selected(mixer_selected)',
     '.clk(clk),.reset_n(reset_n && !mcu_reset),.enabled(1\'b1),\n        .io_base(io_base),.io_addr(io_addr),.io_read(io_read),.io_write(io_write),.io_wdata(io_wdata),\n        .io_selected(mixer_selected)'),
    ('FM held by the DSP program', CARD, '.clk(clk),.reset_n(reset_n),.enabled(1\'b1),\n        .io_base(io_base),.io_addr(io_addr),.io_read(io_read),.io_write(io_write),.io_wdata(io_wdata),\n        .io_selected(fm_selected)',
     '.clk(clk),.reset_n(card_on),.enabled(1\'b1),\n        .io_base(io_base),.io_addr(io_addr),.io_read(io_read),.io_write(io_write),.io_wdata(io_wdata),\n        .io_selected(fm_selected)'),
    ('level 0', LEVELS, "3'd0:gain=18'sd164;", "3'd0:gain=18'sd0;"), ('level 1', LEVELS, "18'sd2067;", "18'sd2167;"),
    ('level 2', LEVELS, "18'sd3277;", "18'sd3077;"), ('level 3', LEVELS, "18'sd5193;", "18'sd4793;"),
    ('level 4', LEVELS, "18'sd8231;", "18'sd8731;"), ('level 5', LEVELS, "18'sd13045;", "18'sd12045;"),
    ('level 6', LEVELS, "18'sd20675;", "18'sd21675;"), ('level 7', LEVELS, "default:gain=18'sd32768;", "default:gain=18'sd32767;"),
    ('voice sign', LEVELS, '{{3{!v[7]}},v[6:0],8\'h00}', '{{3{v[7]}},v[6:0],8\'h00}'),
    ('voice not muted', LEVELS, "code=mute ? 18'sd0 :", "code=1'b0 ? 18'sd0 :"),
    ('voice left level', LEVELS, 'code(voice_left,voice_mute)*gain(voice_volume[5:3])', 'code(voice_left,voice_mute)*gain(voice_volume[2:0])'),
    ('voice right level', LEVELS, 'code(voice_right,voice_mute)*gain(voice_volume[2:0])', 'code(voice_right,voice_mute)*gain(voice_volume[5:3])'),
    ('voice right source', LEVELS, 'code(voice_right,voice_mute)*gain(voice_volume[2:0])', 'code(voice_left,voice_mute)*gain(voice_volume[2:0])'),
    ('FM left level', LEVELS, 'first[2]<=$signed({{2{fm[15]}},fm})*gain(fm_volume[5:3]);', 'first[2]<=$signed({{2{fm[15]}},fm})*gain(fm_volume[2:0]);'),
    ('FM right level', LEVELS, 'first[3]<=$signed({{2{fm[15]}},fm})*gain(fm_volume[2:0]);', 'first[3]<=$signed({{2{fm[15]}},fm})*gain(fm_volume[5:3]);'),
    ('master sides', LEVELS, 'master_left=gain(master_volume[5:3]),master_right=gain(master_volume[2:0])', 'master_left=gain(master_volume[2:0]),master_right=gain(master_volume[5:3])'),
    ('no master on the voice', LEVELS, 'second[0]<=$signed(first[0][32:15])*master_left;', "second[0]<=$signed(first[0][32:15])*18'sd32768;"),
    ('no master on the right voice', LEVELS, 'second[1]<=$signed(first[1][32:15])*master_right;', "second[1]<=$signed(first[1][32:15])*18'sd32768;"),
    ('no master on the FM', LEVELS, 'second[2]<=$signed(first[2][32:15])*master_left;', "second[2]<=$signed(first[2][32:15])*18'sd32768;"),
    ('right FM takes the left master', LEVELS, 'second[3]<=$signed(first[3][32:15])*master_right;', 'second[3]<=$signed(first[3][32:15])*master_left;'),
    ('first product one bit down', LEVELS, 'second[0]<=$signed(first[0][32:15])', 'second[0]<=$signed(first[0][33:16])'),
    ('output one bit up', LEVELS, 'voice_out_left=second[0][30:15]', 'voice_out_left=second[0][29:14]'),
    ('FM output from the voice', LEVELS, 'fm_out_left=second[2][30:15]', 'fm_out_left=second[0][30:15]'),
    ('right FM output', LEVELS, 'fm_out_right=second[3][30:15]', 'fm_out_right=second[2][30:15]'),
    ('right voice output', LEVELS, 'voice_out_right=second[1][30:15]', 'voice_out_right=second[0][30:15]'),
    ('compact chip never out of reset', OPL, 'localparam integer RB=COMPACT!=0 ? 7 : 3;', 'localparam integer RB=COMPACT!=0 ? 31 : 3;'),
]


def parse(path):
    return [l.split() for l in path.read_text().splitlines()]


def kinds(log, kind):
    return [l[1:-1] for l in log if l[0] == kind]


def near(got, want, percent, floor=3):
    return abs(got - want) <= floor + abs(want) * percent / 100


def documented(name, log):
    """The values the documents give, on the log of the small card."""
    bad = []

    def want(ok, text):
        if not ok:
            bad.append(text)
    reads = [int(x[0], 16) for x in kinds(log, 'READ') if x[0] != 'timeout']
    ins = [(int(a, 16), int(b, 16)) for a, b in kinds(log, 'IN')]
    levels = [(int(a), int(b)) for a, b in kinds(log, 'LEVEL')]
    peaks = [(int(a), int(b)) for a, b in kinds(log, 'PEAK')]
    voice = [(int(a, 16), int(b, 16)) for a, b in kinds(log, 'VOICE')]
    taken = [int(x[0], 16) for x in kinds(log, 'DMA')]
    times = [int(l[-1]) for l in log if l[0] == 'DMA']
    want(not kinds(log, 'OVERRUN') and not any('timeout' in l for l in log), 'mailbox overrun or timeout')
    if name == 'detect':
        ours = {int(a, 16) for a, b in kinds(log, 'MAP') if b == '1'}
        want(ours == {0x220, 0x221, 0x222, 0x223, 0x224, 0x225, 0x226, 0x228, 0x229, 0x22a, 0x22c, 0x22e, 0x388, 0x389, 0x38a, 0x38b},
             'port map %s' % sorted(hex(x) for x in ours))
        want(reads[:3] == [0xaa, 3, 2], 'reset and version: %s' % reads[:3])
        want(reads[3:8] == [0xaa, 0x3c, 0x00, 0xff, 0x00], 'E0h complement, E4h/E8h test register, D8h speaker status: %s' % reads[3:8])
        want(reads[-3:] == [0xaa, 3, 2], 'second reset')
        want(ins[0][1] & 0x80 and not ins[1][1] & 0x80, 'DSP busy before its first reset, nothing to read')
        rest = ins[2:]
        for n, p in enumerate(FM_PAIRS):
            want(rest[2 * n] == (p, 0x06) and rest[2 * n + 1] == (p + 1, 0xff), 'FM status at %03Xh: %s' % (p, rest[2 * n:2 * n + 2]))
        rest = rest[2 * len(FM_PAIRS):]
        for n, p in enumerate(FM_PAIRS):
            got = [v for _, v in rest[3 * n:3 * n + 3]]
            want(got == [0x06, 0xc6, 0x06], 'FM timer 1 through %03Xh: %s' % (p, got))
        rest = rest[3 * len(FM_PAIRS):]
        regs = {0x04: 0x88, 0x22: 0x88, 0x26: 0x88, 0x0a: 0, 0x0c: 0, 0x0e: 0, 0x28: 0, 0x2e: 0}
        got = [v for _, v in rest[:0x40]]
        want(got == [regs.get(i, 0xff) for i in range(0x40)], 'mixer after reset: %s' % got)
        want(rest[0x40] == (0x224, 0xff), 'mixer index port reads FFh')
        want(len(kinds(log, 'IRQ')) == 1, 'F2h asks for one interrupt')
        want(rest[0x41][1] & 0x7f == 0x7f, 'status port low bits')
    if name == 'mixer':
        mask = {0x04: 0xee, 0x22: 0xee, 0x26: 0xee, 0x28: 0xee, 0x2e: 0xee, 0x0a: 0x06, 0x0c: 0x2e, 0x0e: 0x22}
        state = {0x04: 0x88, 0x22: 0x88, 0x26: 0x88, 0x0a: 0, 0x0c: 0, 0x0e: 0, 0x28: 0, 0x2e: 0}
        k = 0
        for v in (0xff, 0x00, 0xaa, 0x55):
            for i in MIXER:
                state[i] = v & mask[i]
                got = [x for _, x in ins[k:k + 8]]
                k += 8
                want(got == [state[j] for j in MIXER], 'mixer %02Xh=%02Xh reads %s' % (i, v, got))
        full = [mask.get(j, 0xff) for j in range(0x40)]
        want([x for _, x in ins[k:k + 0x40]] == full, 'every register at its documented bits, no mirrors')
        k += 0x40
        want([x for _, x in ins[k:k + 8]] == [mask[j] for j in MIXER], 'a DSP reset leaves the mixer')
        k += 8
        want(ins[k] == (0x224, 0xff), 'index port')
        reset = {0x04: 0x88, 0x22: 0x88, 0x26: 0x88, 0x0a: 0, 0x0c: 0, 0x0e: 0, 0x28: 0, 0x2e: 0}
        want([x for _, x in ins[k + 1:k + 0x41]] == [reset.get(j, 0xff) for j in range(0x40)], 'reset by a write to 00h')
        want([x for _, x in ins[k + 0x41:]] == [0x88, 0x66], 'index kept between accesses')
    if name == 'direct':
        def code(v):
            return (v - 128) * 256
        k = 0
        for v in (0x00, 0x40, 0x80, 0xC1, 0xFF, 0x7E, 0x01):        # voice 4, master 4 after reset
            w = code(v) * 10 ** (-24 / 20)
            want(near(levels[k][0], w, 1) and near(levels[k][1], w, 1), 'DAC %02X at the reset levels: %s wanted %d' % (v, levels[k], w))
            k += 1
        for lv in range(8):
            for v in (0xF0, 0x13):
                wl, wr = code(v) * 10 ** (GAIN_DB[lv] / 20), code(v) * 10 ** (GAIN_DB[7 - lv] / 20)
                want(near(levels[k][0], wl, 1) and near(levels[k][1], wr, 1), 'voice level %d/%d: %s wanted %d %d' % (lv, 7 - lv, levels[k], wl, wr))
                k += 1
        for lv in range(8):
            for v in (0xE5, 0x08):
                wl, wr = code(v) * 10 ** (GAIN_DB[7 - lv] / 20), code(v) * 10 ** (GAIN_DB[lv] / 20)
                want(near(levels[k][0], wl, 1) and near(levels[k][1], wr, 1), 'master level %d/%d: %s wanted %d %d' % (7 - lv, lv, levels[k], wl, wr))
                k += 1
        wl = code(0xD0) * 10 ** ((GAIN_DB[2] + GAIN_DB[5]) / 20)
        wr = code(0xD0) * 10 ** ((GAIN_DB[3] + GAIN_DB[1]) / 20)
        want(near(levels[k][0], wl, 1.5) and near(levels[k][1], wr, 1.5), 'both levels: %s wanted %d %d' % (levels[k], wl, wr))
        want(levels[k + 1] == (0, 0), 'speaker off: %s' % (levels[k + 1],))
        # The DSP's program sets its DAC to the middle (80h) when it turns the speaker on.
        want(levels[k + 2] == (0, 0), 'speaker on again: %s' % (levels[k + 2],))
        want(reads[1:] == [0x9c, 0x21], 'direct conversion returns the converter: %s' % reads[1:])
    if name == 'single':
        want(taken[:32] == [(0x10 + 3 * i) & 255 for i in range(32)] and len(taken) == 32 + 8 + 4 + 1, 'bytes taken: %d' % len(taken))
        want(len(kinds(log, 'IRQ')) == 4, 'one interrupt a block')
        want([a for a, _ in voice][-45:] == taken, 'DAC follows the bytes')
        want(all(a == b for a, b in voice), 'mono: both channels')
        for first, n, period in ((1, 30, 256 - 0xD3), (33, 6, 256 - 0xA5), (41, 2, 256 - 0x06)):
            d = [(times[i + 1] - times[i]) / 48 for i in range(first, first + n)]
            want(all(abs(x - period) <= 0.03 * period + 0.6 for x in d) and abs(sum(d) / len(d) - period) < 0.26,
                 'sample period %d us: %s' % (period, ['%.1f' % x for x in d[:6]]))
    if name == 'auto':
        want(len(kinds(log, 'IRQ')) == 5 and len(taken) == 80, 'five blocks of sixteen: %d bytes' % len(taken))
        want(reads[-2:] == [3, 2], 'DSP answers after the stream')
    if name == 'highspeed':
        want(len(kinds(log, 'IRQ')) >= 4 and taken[:32] == [(1 + 0x11 * i) & 255 for i in range(32)], 'high-speed blocks')
        d = [(times[i + 1] - times[i]) / 48 for i in range(2, 30)]
        want(abs(sum(d) / len(d) - 22) < 0.26, 'high-speed sample period 22 us: %.2f' % (sum(d) / len(d)))
        want(reads[-3:] == [0xaa, 3, 2] or reads[-2:] == [3, 2], 'reset leaves high speed')
    if name == 'stereo':
        seq = [v for i, v in enumerate(voice) if i == 0 or v != voice[i - 1]]
        want((0x21, 0x80) in seq or any(a == 0x21 for a, b in seq), 'first byte of the stream goes left: %s' % seq[:6])
        block = [(0x21 + 0x0d * i) & 255 for i in range(8)]
        pairs = [(block[i], block[i + 1]) for i in range(0, 8, 2)]
        at = [i for i, v in enumerate(seq) if v == pairs[0]]
        want(bool(at) and all(p in seq[at[0]:] for p in pairs), 'eight bytes left, right, left, right: %s' % seq[:12])
        want((0x55, 0x55) in seq, 'equal bytes reach both channels')
        want(len(levels) == 3 and near(levels[0][0], (0xe0 - 128) * 256, 1.5)
             and near(levels[0][1], (0x50 - 128) * 256 * 10 ** (-8 / 20), 1.5), 'odd block of three: left C0h, E0h; right 50h: %s' % levels[:1])
        want(near(levels[1][1], (0x30 - 128) * 256 * 10 ** (-8 / 20), 1.5) and near(levels[1][0], (0x71 - 128) * 256, 1.5),
             'after an odd block the channels stay changed: %s' % levels[1:2])
        want(near(levels[2][0], (0x9a - 128) * 256 * 10 ** (-24 / 20), 1.5) and levels[2][0] == levels[2][1], 'mono after a mixer reset: %s' % levels[2:])
    if name == 'fm':
        want(peaks[0] == (0, 0), 'silence before the tone: %s' % (peaks[0],))
        full = peaks[1][0]
        want(full > 1500 and peaks[1][0] == peaks[1][1], 'tone on both channels: %s' % (peaks[1],))
        want(near(peaks[2][0], full, 3) and near(peaks[2][1], full * 10 ** (-16 / 20), 3), 'FM right at level 3: %s' % (peaks[2],))
        want(near(peaks[3][0], full * 10 ** (-24 / 20), 3) and near(peaks[3][1], full, 3), 'FM 2/7 under master 6/7: %s' % (peaks[3],))
        want(near(peaks[4][0], full * 10 ** (-46 / 20), 3, 2) and near(peaks[4][1], full, 3), 'master 0/7: %s' % (peaks[4],))
        want(near(peaks[5][0], full, 3), 'speaker off and a DSP reset leave the FM: %s' % (peaks[5],))
        want(near(peaks[6][0], full + 127 * 256 * 10 ** (-12 / 20), 4), 'voice and FM add: %s' % (peaks[6],))
        want(peaks[7][0] < full // 20, 'tone released through base+8 and base+2: %s' % (peaks[7],))
    if name == 'record':
        want(kinds(log, 'RECORD') == [['6b']] * 8, 'eight converter bytes by DMA: %s' % kinds(log, 'RECORD')[:3])
        want(len(kinds(log, 'IRQ')) == 4, 'interrupts')
    if name == 'empty':
        want(ins[0][1] == 0xff and ins[1][1] == 0x7f and ins[3][1] == 0xff and ins[4][1] == 0x7f and ins[5][1] == 0x7f,
             'DSP in reset: busy, nothing to read: %s' % ins[:6])
        want(ins[6][1] == 0x88 and ins[7][1] == 0x66, 'mixer without the DSP: %s' % ins[6:8])
        want([v for _, v in ins[8:11]] == [0x06, 0xc6, 0x06], 'FM without the DSP: %s' % ins[8:11])
        # The port latches of a microcontroller in reset are high: the DAC code is FFh, and the card keeps the voice silent.
        want(levels == [(0, 0)] and len(voice) <= 1 and not reads, 'no voice')
    return bad


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--output', type=Path, required=True)
    ap.add_argument('--firmware', type=Path, required=True)
    ap.add_argument('--peripherals', type=Path, required=True)
    ap.add_argument('--reference', type=Path, required=True)
    ap.add_argument('--jtopl', type=Path, required=True)
    ap.add_argument('--only', default='')
    ap.add_argument('--mutants', action='store_true')
    ap.add_argument('--mutant', default='', help='run the mutants whose name contains this')
    ap.add_argument('--part', default='', help='I/N: with --mutants, only every Nth mutant from the Ith')
    ap.add_argument('--references', type=Path, help='the output directory of an earlier whole run: its logs of the other card are used and the two cards are not run again')
    ap.add_argument('--iverilog', default='iverilog')
    ap.add_argument('--vvp', default='vvp')
    ap.add_argument('--prefix', default='')
    a = ap.parse_args()
    out = a.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    prefix = shlex.split(a.prefix) if a.prefix else []
    ref, jt = a.reference.resolve(), a.jtopl.resolve()
    data = a.firmware.read_bytes()
    if len(data) != 4096:
        data = bytes(int(x, 16) for x in data.split())
    assert len(data) == 4096, 'the DSP image is 4096 bytes'
    rom = out / 'program.rom'
    (out / 'jtopl_compact_rom.mem').write_bytes((jt / 'jtopl_compact_rom.mem').read_bytes())
    for f in (ref / 'generated').glob('*.uc'):                  # the reference core reads its microcode from the run's directory
        (out / f.name).write_bytes(f.read_bytes())
    ours = ['rtl/card/sb_pro2_compact_card.sv', 'rtl/card/sb_pro2_levels.sv', 'rtl/card/sb_card_bridge.sv', 'rtl/card/sb_pro_mixer.sv',
            'rtl/card/sb_pro_stereo.sv', 'rtl/opl/sb_pro_opl2.sv', 'tests/sb_pro2_compact_tb.sv']
    theirs = ['rtl/card/sb_pro2_card.sv', 'rtl/card/sb_card_mcu.sv', 'rtl/mcu/sb_firmware_store.sv', 'rtl/mcu/sb_mcu_iram.sv',
              'rtl/card/sb_gameport.sv', 'rtl/card/sb_pro2_audio.sv']
    outside = [str(a.peripherals.resolve() / 'rtl/chips/palim_mcs51.sv')] + [str(f) for f in sorted(jt.glob('*.v'))]
    jt8051 = [str(f) for f in sorted((ref / 'hdl').glob('*.v'))]

    def compile_(vvp, replace=None, reference=True):
        files = [str(replace[1] if replace and x == replace[0] else ROOT / x) for x in ours + (theirs if reference else [])]
        cmd_ = [a.iverilog, '-g2012', '-DSIMULATION', '-DJTOPL_ROM_MODEL', '-I', str(ref / 'generated'), '-I', str(ref / 'hdl'),
                         '-s', 'sb_pro2_compact_tb', '-o', str(vvp)] + ([] if reference else ['-DNO_REFERENCE']) + files + outside + (jt8051 if reference else [])
        r = subprocess.run(cmd_, capture_output=True, text=True)
        return r.returncode, (r.stdout + r.stderr)

    def simulate(vvp, name, script, tag, empty=False):
        s, fa, fb = (out / ('%s_%s%s' % (tag, name, x)) for x in ('.script', '.core', '.reference'))
        s.write_text(''.join('%08X\n' % w for w in script + [0]))
        rom.write_text(''.join('%02X\n' % b for b in data))
        try:
            r = subprocess.run(prefix + [a.vvp, '-n', str(vvp), '+rom=' + rom.as_posix(), '+script=' + s.as_posix(), '+core=' + fa.as_posix(),
                                         '+reference=' + fb.as_posix(), '+crc=%08x' % zlib.crc32(data), '+noprogram=%d' % empty], cwd=str(out), capture_output=True, text=True)
        finally:
            rom.unlink()
            s.unlink()
        if r.returncode:
            return None, None, (r.stdout + r.stderr)[-1500:]
        return parse(fa), (parse(fb) if fb.exists() else None), ''

    def compare(name, core, other):
        """Differences between the two logs, as text."""
        text = []
        for k in sorted(set(l[0] for l in core + other)):
            x, y = [l for l in core if l[0] == k], [l for l in other if l[0] == k]
            if k == 'CMD':
                continue
            if k == 'PEAK':
                for p, q in zip(x, y):
                    if not all(near(int(p[i]), int(q[i]), 3, 6) for i in (1, 2)):
                        text.append('PEAK %s / %s' % (' '.join(p[1:3]), ' '.join(q[1:3])))
                if len(x) != len(y):
                    text.append('PEAK count')
                continue
            if k == 'VOICE':
                # A channel that passes through a value for a moment on one side only is no difference.
                def settled(v):
                    keep = [e for i, e in enumerate(v) if i + 1 == len(v) or int(v[i + 1][-1]) - int(e[-1]) > 480]
                    return [e[1:3] for i, e in enumerate(keep) if i == 0 or e[1:3] != keep[i - 1][1:3]]
                if settled(x) != settled(y):
                    a_, b_ = settled(x), settled(y)
                    i = next((i for i in range(min(len(a_), len(b_))) if a_[i] != b_[i]), min(len(a_), len(b_)))
                    text.append('VOICE: %d and %d levels, first difference at %d: %s / %s' % (len(a_), len(b_), i, a_[i:i + 2], b_[i:i + 2]))
                continue
            if [l[:-1] for l in x] != [l[:-1] for l in y]:
                i = next((i for i in range(min(len(x), len(y))) if x[i][:-1] != y[i][:-1]), min(len(x), len(y)))
                text.append('%s: %d and %d events, first difference at %d: %s / %s' % (
                    k, len(x), len(y), i, ' '.join(x[i]) if i < len(x) else '-', ' '.join(y[i]) if i < len(y) else '-'))
        return text

    bad, total, refs = 0, 0, {}
    todo = {k: v for k, v in SCRIPTS.items() if a.only in k}
    if a.references:
        refs = {k: parse(a.references.resolve() / ('run_%s.reference' % k)) for k in todo}
    else:
        code, text = compile_(out / 'card.vvp')
        if code:
            sys.exit(text[-4000:])
    for name, script in ({} if a.references else todo).items():
        core, other, err = simulate(out / 'card.vvp', name, FEEDBACK + script, 'run')
        if core is None:
            sys.exit(err)
        refs[name] = other
        diff = compare(name, core, other) + documented(name, core)
        counts = ', '.join('%s %d' % (k, sum(1 for l in core if l[0] == k)) for k in sorted(set(l[0] for l in core)) if k != 'CMD')
        dt = [int(l[-1]) for l in core if l[0] == 'DMA']
        dr = [int(l[-1]) for l in other if l[0] == 'DMA']
        period = ''
        if len(dt) > 8 and len(dr) > 8:
            period = '; first sample periods %.2f us, reference %.2f us' % ((dt[8] - dt[1]) / 7 / 48, (dr[8] - dr[1]) / 7 / 48)
        print('%s: %s%s' % (name, counts, period), flush=True)
        for t in diff[:8]:
            print('  DIFFERENT ' + t)
        bad += bool(diff)
        total += len(core)
    if a.only in 'empty' and not a.references:
        core, _, err = simulate(out / 'card.vvp', 'empty', FEEDBACK + EMPTY, 'run', empty=True)
        if core is None:
            sys.exit(err)
        diff = documented('empty', core)
        print('empty: %d events' % len(core), flush=True)
        for t in diff[:8]:
            print('  DIFFERENT ' + t)
        bad += bool(diff)
    if bad:
        sys.exit('FAIL: %d sequences differ' % bad)
    if not a.references:
        print('PASS PRO2 COMPACT: %d sequences, %d events the same on both cards and as documented' % (len(todo) + 1, total), flush=True)
    if not (a.mutants or a.mutant):
        return
    code, text = compile_(out / 'alone.vvp', reference=False)
    assert code == 0, text[-3000:]
    survivors = []
    chosen = [m for m in MUTANTS if a.mutant in m[0]]
    if a.part:
        first, step = (int(x) for x in a.part.split('/'))
        chosen = chosen[first - 1::step]
    # The sequences that look at what a file does go first.
    order = {LEVELS: ('direct', 'fm', 'stereo'), OPL: ('fm', 'detect'), CARD: ()}
    for n, (name, path, old, new) in enumerate(chosen):
        source = (ROOT / path).read_text()
        assert source.count(old) == 1, 'mutant %s: text found %d times' % (name, source.count(old))
        m = out / ('mutant_' + Path(path).name)
        (out / 'mutant.vvp').unlink(missing_ok=True)
        m.write_text(source.replace(old, new))
        code, text = compile_(out / 'mutant.vvp', (path, m), reference=False)
        seen = 'does not compile' if code else ''
        if not seen:
            runs = list(todo.items()) + [('empty', EMPTY)]
            for sname, script in sorted(runs, key=lambda r: order[path].index(r[0]) if r[0] in order[path] else 99):
                core, _, err = simulate(out / 'mutant.vvp', sname, FEEDBACK + script, 'mutant', empty=sname == 'empty')
                if core is None:
                    seen = sname + ' (simulation stops)'
                    break
                try:
                    diff = (compare(sname, core, refs[sname]) if sname != 'empty' else []) + documented(sname, core)
                except (IndexError, ValueError, KeyError):          # a log that stops early
                    diff = ['the log is not whole']
                if diff:
                    seen = '%s: %s' % (sname, diff[0][:110])
                    break
        print('%-34s %s' % (name, 'REJECTED ' + seen if seen else 'SURVIVES'), flush=True)
        if not seen:
            survivors.append(name)
        m.unlink()
    print('MUTANTS: %d of %d rejected%s' % (len(chosen) - len(survivors), len(chosen), '; survivors: ' + ', '.join(survivors) if survivors else ''))
    if survivors:
        sys.exit(1)


if __name__ == '__main__':
    main()
