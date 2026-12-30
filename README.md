# palimSoundBlasterPro2

**License: [GPL-3.0-or-later](LICENSE).** Copyright (c) 2026 rtzor (Palimbit).
It is free software, and any core that includes it has to be distributed with
its source under the same terms. Parts by other authors keep their own licenses
and credits; see [License](#license) and [NOTICE.md](NOTICE.md).

A sound card compatible with the Sound Blaster Pro 2 (CT1600) for FPGA
recreations of old PCs, in SystemVerilog. Its DSP is an 8051 that runs the
program of the real card, which the user supplies.

This project is not affiliated with or endorsed by Creative or Yamaha. The
product names say what the card is compatible with.

## Version

0.1.0

The tag `v0.1.0` of this repository marks the commit of this version. Its RTL is
the one of commit `d23c813` of `palimSoundBlasterPro2-dev`, the development repository.

## Status

Experimental. The compact card is in the Olivetti PCS 286 core for the SiDi,
where digitized voice and FM music have been heard on the board. It has not been
compared with a real card. The full card has been run in simulation and
synthesized only.

## How it was made

This core/component was made with generative AI through agentic development:
AI coding agents did the work under the author's direction.

It is experimental and not production-ready, and comes with no warranty or
liability.

## The two cards

| Module | What it is |
| --- | --- |
| `rtl/card/sb_pro2_compact_card.sv` | The card for small FPGAs. The DSP is `palim_mcs51` of palimPCPeripherals. See [compact-card.md](docs/pro2/compact-card.md) |
| `rtl/card/sb_pro2_card.sv` | The full card. The DSP is JT8051. See [card.md](docs/pro2/card.md) |

Both have the DSP with its bus latches, the mixer registers of the CT1345, the
stereo switch, one FM chip and a digital stereo mix.

## What is different from the real card

- The FM chip is an OPL2 (YM3812); the CT1600 has an OPL3.
- The output and input filters are not modelled, nor are the CD, line and
  microphone inputs. Recording is limited.
- There is no CD-ROM interface.
- There is no public schematic of the CT1600 or data sheet of the CT1345. Where
  Creative's programming guide does not say, the documents state the reading
  that was chosen.

[docs/pro2](docs/pro2/README.md) has the scope, the sources and the state of
each block. Most of the technical documents are in Spanish.

## What you need to supply

The program of the DSP (CT1341, version 3.02, 4,096 bytes). It belongs to its
owner and is not in this repository. Without it there is no digitized voice.

## Dependencies

The compact card uses `palim_mcs51` of palimPCPeripherals and JTOPL2 with the
small-area patch that the PCS 286 core carries; `rtl/jtopl` here is the
unmodified JTOPL2 of the full card.
JT8051 is obtained separately ([manifest](config/jt8051-dependency.json)).

## Tests

    python tools/test_pro2_compact.py --help
    python tools/test_pro2_card.py --help
    python tools/test_pro_mixer.py --help
    python tools/test_pro_stereo.py --help

They need Verilator or Icarus Verilog. Those that run the DSP need its program.

## Also in this tree

The repository started as a copy of the Sound Blaster 2.0 card and still holds
it, with its tests and records: [docs/sound-blaster-20.md](docs/sound-blaster-20.md).

## License

The project's own files are GPL-3.0-or-later. JTOPL2 and JT8051 are by Jose
Tejada Gomez (Jotego), GPL-3.0-or-later. [NOTICE.md](NOTICE.md) lists every
part by other authors, with its license.
