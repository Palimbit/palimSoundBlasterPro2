#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Repack the generated JT8051 microcode into a synchronous block-RAM ROM.

Input: the folder made by tools/prepare_mcu.py (jt8051.vh, jt8051_param.vh,
jt8051.uc and manifest.json, generated from the pinned 8051.yaml by the
pinned jtframe generator). Output: a folder with

  jt8051.vh          replacement include for the unmodified jt8051_ctrl.v
  jt8051_packed.uc   the microcode rows that can be reached, 48 bits a row
  jt8051_param.vh    copied unchanged
  manifest.json      the input manifest plus the record of this repack

The generated jt8051.vh reads a 32768x48 table asynchronously at uaddr
(page*64+step), which a FPGA builds in logic. The replacement keeps a packed
address next to uaddr and reads a small table at the NEXT packed address on
the enabled clock edge that loads uaddr, so the microcode word of every
microstep is the same and arrives in the same clock. The opcode-to-first-row
table is logic; subroutine and interrupt entries are constants. The row at
the reset address is a constant presented from a reset until the first
enabled clock, so the reset input reaches registers only, as in the original,
and neither the address nor the enable of the table.

Only rows that the sequencer of jt8051_ctrl.v can reach from reset, for any
opcode and interrupt input, are kept, in the same order, so "next row" is
packed address + 1. Runs with the same contents are stored once. The script
then explores every reachable (uaddr, return address) pair of the original
sequencer together with the packed one and fails unless both read the same
word in every state. No firmware input. Deterministic: no dates in the output.
"""
import argparse, hashlib, json, re, shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WIDTH = 48
PAGE = 64
p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
p.add_argument('--generated', type=Path, default=ROOT / 'build/mcu-deps', help='folder made by prepare_mcu.py')
p.add_argument('--output', type=Path, required=True)
a = p.parse_args()
out = a.output.resolve()
assert out.is_relative_to(ROOT / 'build')
out.mkdir(parents=True, exist_ok=False)
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
source = json.loads((a.generated / 'manifest.json').read_text())
for name, expected in source['generated'].items():
    assert sha(a.generated / name) == expected, name
include = (a.generated / 'jt8051.vh').read_text()
params = (a.generated / 'jt8051_param.vh').read_text()
rows = [int(line, 2) for line in (a.generated / 'jt8051.uc').read_text().split()]
assert len(rows) == 1 << 15 and max(rows) < 1 << WIDTH

# The parts of the generated include that this script understands. Anything
# else in it stops the repack: review the generator's output first.
assert 'reg  [47:0] ucode_rom[0:2**15-1];' in include and 'assign ucode_data = ucode_rom[uaddr];' in include
fields = {name: (int(low), int(width)) for name, low, width in
          re.findall(r'^assign (\w+)\s*= ucode_data\[\s*(\d+)\+:(\d+)\];', include, re.M)}
assert sum(width for _, width in fields.values()) == WIDTH and {'ni', 'jsr_sel'} <= set(fields)
field = lambda row, name: row >> fields[name][0] & (1 << fields[name][1]) - 1
case = re.search(r'always @\* begin\n    case\( jsr_sel \)\n(.*?)    endcase\nend\n', include, re.S)
calls = re.findall(r"^\s+(\w+_JSR):\s*begin jsr_en=1; jsr_ua = 15'h([0-9A-F]+)\*15'd64; end\s*$", case[1], re.M)
case_lines = [line for line in case[1].splitlines() if line.strip()]
assert len(case_lines) == len(calls) + 2
assert case_lines[-2].split() == 'RET_JSR: begin jsr_en=1; jsr_ua = jsr_ret; end'.split()
assert case_lines[-1].split() == "default: begin jsr_en=0; jsr_ua = 'h00; end".split()
value = lambda name, bits: int(re.search(rf"\b{name}\s*=\s*{bits}'([dh])([0-9A-Fa-f]+)", params)[0].split("'")[1][1:],
                               16 if f"{bits}'h" in re.search(rf"\b{name}\s*=\s*{bits}'[dh][0-9A-Fa-f]+", params)[0] else 10)
target = {value(name, 6): int(page, 16) * PAGE for name, page in calls}   # jsr_sel -> uaddr
RET = value('RET_JSR', 6)
FETCH0 = value('FETCH0_SEQA', 15)
ISR = value('ISR_SEQA', 15)
assert RET not in target and len(target) == len(calls)
opcode = lambda ir: ir * PAGE
MASK = (1 << 15) - 1


def step(uaddr, jsr_ret):
    """Next (uaddr, jsr_ret) states of jt8051_ctrl.v on an enabled clock."""
    row = rows[uaddr]
    sel = field(row, 'jsr_sel')
    if sel == RET:
        return [(jsr_ret, uaddr + 1 & MASK)]
    if sel in target:
        return [(target[sel], uaddr + 1 & MASK)]
    if field(row, 'ni'):
        return [(entry, jsr_ret) for entry in [ISR] + [opcode(ir) for ir in range(256)]]
    return [(uaddr + 1 & MASK, jsr_ret)]


# Reachable states from reset (uaddr FETCH0, jsr_ret 0).
seen = {(FETCH0, 0)}
todo = [(FETCH0, 0)]
while todo:
    for state in step(*todo.pop()):
        if state not in seen:
            seen.add(state)
            todo.append(state)
# A row is kept if the sequencer can be at it or hold it as a return address.
kept = sorted({u for u, _ in seen} | {r for _, r in seen})
runs = []
for u in kept:
    if runs and runs[-1][-1] + 1 == u:
        runs[-1].append(u)
    else:
        runs.append([u])
packed, place, stored = [], {}, {}
for run in runs:
    words = tuple(rows[u] for u in run)
    if words not in stored:
        stored[words] = len(packed)
        packed += words
    for offset, u in enumerate(run):
        place[u] = stored[words] + offset
used = len(packed)
bits = max(1, (used - 1).bit_length())
depth = 1 << bits
assert bits <= 12, 'packed microcode above 4096 rows'
packed += [0] * (depth - len(packed))
PMASK = depth - 1


def packed_step(paddr, pret, ir=None, irq_take=False):
    """The packed sequencer of the include written below."""
    row = packed[paddr]
    sel = field(row, 'jsr_sel')
    if sel == RET:
        return pret, paddr + 1 & PMASK
    if sel in target:
        return place[target[sel]], paddr + 1 & PMASK
    if field(row, 'ni'):
        return place[ISR] if irq_take else place[opcode(ir)], pret
    return paddr + 1 & PMASK, pret


# Proof by exploration: both sequencers, run together from reset over every
# input, read the same word in every state.
start = (FETCH0, 0, place[FETCH0], place[0])
both = {start}
todo = [start]
while todo:
    uaddr, jsr_ret, paddr, pret = todo.pop()
    row = rows[uaddr]
    assert packed[paddr] == row, f'word differs at uaddr {uaddr:04x}'
    sel = field(row, 'jsr_sel')
    if sel != RET and sel not in target and field(row, 'ni'):
        nexts = [((ISR, jsr_ret), packed_step(paddr, pret, irq_take=True))]
        nexts += [((opcode(ir), jsr_ret), packed_step(paddr, pret, ir=ir)) for ir in range(256)]
    else:
        nexts = [(step(uaddr, jsr_ret)[0], packed_step(paddr, pret))]
    for (u, r), (pa, pr) in nexts:
        state = (u, r, pa, pr)
        if state not in both:
            both.add(state)
            todo.append(state)
assert {(u, r) for u, r, _, _ in both} == seen

original = include.split('reg jsr_en;')[0]
assert original == '', 'unexpected text before the declarations of jt8051.vh'
field_lines = re.findall(r'^assign \w+\s*= ucode_data\[\s*\d+\+:\d+\];$', include, re.M)
wire_lines = re.findall(r'^// wire.*$', include, re.M)
text = f'''/* SPDX-FileCopyrightText: 2026 Jose Tejada Gomez
 * SPDX-License-Identifier: GPL-3.0-or-later */
// Microcode storage and sequencing tables of jt8051_ctrl.v. Derived work:
// the field layout, the subroutine table and the rows of jt8051_packed.uc
// come from jt8051.vh and jt8051.uc, generated from modules/jt8051/ucode/
// 8051.yaml by the jtframe microcode generator (jotego/jtcores {source['commit'][:8]}).
// Packing by tools/repack_jt8051_ucode.py, (c) 2026 rtzor (Palimbit),
// GPL-3.0-or-later. Do not edit: run the script again.
//
// The table holds the {len(kept)} rows the sequencer can reach, in {len(stored)} runs stored
// once each ({used} rows of {depth}). paddr is the packed address of uaddr. The table
// is read at the next packed address on the enabled clock edge that loads
// uaddr. From a reset until the first enabled clock the row at the reset
// address is presented as a constant. ucode_data is the row at uaddr, as with
// an asynchronous read at uaddr.

reg jsr_en;
reg [14:0] jsr_ua, jsr_ret, uaddr;
reg [{bits - 1}:0] jsr_pa, jsr_pret, paddr, pnext, op_pa;
reg ucode_rst;

''' + '\n'.join(wire_lines[:11]) + '\n\n' + '\n'.join(wire_lines[11:]) + f'''

(* ramstyle = "M10K" *) reg [{WIDTH - 1}:0] ucode_rom[0:{depth - 1}];
reg  [{WIDTH - 1}:0] ucode_q;
wire [{WIDTH - 1}:0] ucode_data;

initial begin
    $readmemb("jt8051_packed.uc",ucode_rom);
end

// The row at the reset address ({FETCH0:04X}h) while the table has not been read.
assign ucode_data = ucode_rst ? {WIDTH}'b{rows[FETCH0]:0{WIDTH}b} : ucode_q;

''' + '\n'.join(field_lines) + '''


always @* begin
    case( jsr_sel )
'''
D = lambda address: f"{bits}'d{address}"
for name, page in calls:
    text += (f"        {name + ':':<15} begin jsr_en=1; jsr_ua = 15'h{page}*15'd64; "
             f"jsr_pa = {D(place[int(page, 16) * PAGE])}; end\n")
text += f'''        {'RET_JSR:':<15} begin jsr_en=1; jsr_ua = jsr_ret; jsr_pa = jsr_pret; end
        {'default:':<15} begin jsr_en=0; jsr_ua = 'h00; jsr_pa = {D(0)}; end
    endcase
end

// First row of each opcode.
always @* begin
    case( ir )
'''
for ir in range(256):
    text += f"        8'h{ir:02X}: op_pa = {D(place[opcode(ir)])};\n"
text += f'''    endcase
end

// The packed address that follows, as jt8051_ctrl.v chooses the next uaddr.
always @* begin
    pnext = paddr+1'd1;
    if (ni) pnext = irq_take ? {D(place[ISR])} : op_pa;
    if (jsr_en) pnext = jsr_pa;
end

always @(posedge clk) begin
    if (cen) ucode_q <= ucode_rom[pnext];
    if (rst) begin
        paddr     <= {D(place[FETCH0])};
        jsr_pret  <= {D(place[0])};
        ucode_rst <= 1'b1;
    end else if (cen) begin
        paddr     <= pnext;
        ucode_rst <= 1'b0;
        if (jsr_en) jsr_pret <= paddr+1'd1;
    end
end
'''
(out / 'jt8051.vh').write_text(text, newline='\n')
(out / 'jt8051_packed.uc').write_text(''.join(f'{row:0{WIDTH}b}\n' for row in packed), newline='\n')
shutil.copyfile(a.generated / 'jt8051_param.vh', out / 'jt8051_param.vh')
manifest = dict(source, core_modified=True,
                generated={name: sha(out / name) for name in ('jt8051.vh', 'jt8051_param.vh', 'jt8051_packed.uc')},
                repack=dict(tool='tools/repack_jt8051_ucode.py', tool_sha256=sha(Path(__file__).resolve()),
                            input=source['generated'], rows_reachable=len(kept), runs=len(runs),
                            runs_stored=len(stored), rows_stored=used, depth=depth, width=WIDTH,
                            sequencer_states_checked=len(both)))
(out / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', newline='\n')
print(f'Repacked JT8051 microcode: {len(kept)} reachable rows of {len(rows)}, {len(runs)} runs, '
      f'{len(stored)} stored, {used} rows in a {depth}x{WIDTH} table; {len(both)} sequencer states equal')
