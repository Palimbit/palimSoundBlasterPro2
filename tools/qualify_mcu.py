#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Repeat the local two-firmware/two-clock MCU qualification and two mutants."""
import argparse,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--output',type=Path,required=True)
p.add_argument('--anchor',type=Path,default=ROOT/'reference/snark-barker/firmware/sb.hex')
p.add_argument('--creative',type=Path,required=True)
a=p.parse_args();out=a.output.resolve()
assert out.is_relative_to(ROOT/'build');out.mkdir(parents=True,exist_ok=False)
for label,rom,minor,clock,mutant in [
    ('anchor-50',a.anchor,1,50000000,None),('anchor-28',a.anchor,1,28125000,None),
    ('creative-50',a.creative,2,50000000,None),('creative-28',a.creative,2,28125000,None),
    ('negative-irq',a.anchor,1,50000000,'irq'),('negative-movx',a.anchor,1,50000000,'movx-live')]:
    command=[sys.executable,str(ROOT/'tools/test_mcu.py'),'--output',str(out/label),
        '--firmware',str(rom.resolve()),'--minor',str(minor),'--clock',str(clock)]
    if mutant:command+=['--negative-control',mutant]
    subprocess.run(command,cwd=ROOT,check=True)
