# The Sound Blaster 2.0 card of this repository

This was the README of the card that this repository started from. The card is
still in the tree; the subject of the repository is the Sound Blaster Pro 2
([README](../README.md)).

**A Sound Blaster 1.0-inspired sound peripheral for FPGA-based PC XT systems.**

This independent Palimbit project combines its own peripheral and audio logic
with separately obtained, credited open-source cores. It uses JT8051 for the
DSP microcontroller, two Sorgelig SAA1099 cores for CMS audio, and an external
OPL2 endpoint. Its electrical reference is Eric Schlaepfer's Snark Barker.
Active targets are **MiSTer and EP4CE55 boards with DeMiSTify**.

[Documentation](README.md) · [Usage](usage.md) ·
[Status](project-status.md) · [Architecture](xt-target-boundary.md) ·
[Credits and licenses](#credits-and-licenses)

The sources can be consumed as a [commit-pinned submodule](submodule.md).
The generic peripheral and MiSTer/PCS86 integration have separate source lists.
**BIOS, DSP firmware and external HDL dependencies are not bundled.** See the
[firmware guide](firmware.md) and [dependency records](licensing.md).
Most supporting technical documents are currently in Spanish.

## Credits and licenses

This project builds on the work of the following authors and projects. External
cores retain their original authorship and license notices; the Palimbit name
does not imply authorship of those cores.

| Component or reference | Authors and origin | Use and license record |
|---|---|---|
| Pro 2 FM (OPL2) | **Jose Tejada Gomez (Jotego)**, [jotego/jtopl](https://github.com/jotego/jtopl) revision `7ac0c819ad274e208206f2acccbbde80aa06ed1a`. | JTOPL2 bundled unmodified in `rtl/jtopl`, **GPL-3.0-or-later**, with its LICENSE. [Dependency manifest](../config/jtopl2-dependency.json). |
| CMS sound generators | **Sorgelig**, whose SAA1099 header credits **Miguel Angel Rodriguez Jodar** (`SAA1099.v`) and **Dave Hooper** (SAASound). Obtained from [SAM-Coupe_MiSTer](https://github.com/MiSTer-devel/SAM-Coupe_MiSTer/blob/9888045b41b0a9a51cf6a1c56dc7fde6d3e9d264/rtl/saa1099.sv). | Two unmodified instances connected by this project's `sb_cms_pair` wrapper. Upstream header: **GPL-2.0-or-later**. [Revision and hashes](cms-dependency.json). |
| DSP microcontroller | **Jose Tejada Gomez (Jotego)** and [JTCORES](https://github.com/jotego/jtcores). | JT8051 with unmodified HDL, **GPL-3.0-or-later**, with firmware supplied separately; the Pro 2 card packs its generated microcode table (recorded in the manifest). [Dependency manifest](../config/jt8051-dependency.json). |
| OPL2 synthesis | **Greg Taylor**, [gtaylormb/opl2_fpga](https://github.com/gtaylormb/opl2_fpga/tree/e1abf4b83052be781d74b2e3e4c76bc641d7328e); upstream headers also credit **Robson Cozendey** (Java OPL3) and **Steffen Ohrendorf** (C++ OPL3). | External synthesizer; reviewed files specify **LGPL-3.0-or-later**. Tests use a previously adapted preparation, not unmodified upstream. Its existing interface/timer adapter is **GPL-3.0-or-later**. [Origin and adaptations](opl.md). |
| Electrical reference | **Eric Schlaepfer (TubeTime)**, [Snark Barker](https://github.com/schlae/snark-barker/tree/56ed836bd18a120ae084216a1a2f9f8f1fc77076). | Hardware reference; upstream README declares **CC BY-SA 4.0**. The reference project and its firmware are not bundled. [Inventory and rights evidence](reference-inventory.json). |
| Compact PCM output | [**Palimbit/OlivettiPCS86**](https://github.com/Palimbit/OlivettiPCS86/tree/49ba3189dc6f9819de251aaa0f8ae1b090c6faa1). | Adapted MIT-licensed PCM modules and tests with retained notices, hashes and rename records. [Provenance](compact-pcm.md). |
| DSP firmware research | **Eric Schlaepfer (TubeTime)**, [sb-firmware](https://github.com/schlae/sb-firmware/tree/a45580807f0aaec4469977e6b8a9d32f060319c9), and Snark Barker. | External disassemblies and images used as research/test inputs, not Palimbit-authored firmware. Excluded from this repository. [Provenance](firmware-provenance.json). |

The project's own files are licensed **GPL-3.0-or-later** (root
[LICENSE](../LICENSE), GPL version 3; SPDX notice in each file). The four compact
PCM files adapted from Palimbit/OlivettiPCS86 keep their MIT notices
([MIT text](../LICENSES/MIT.txt)). **Licenses apply per file.** The root license
does not relicense dependencies, firmware or reference material.

[NOTICE.md](../NOTICE.md) and [Licenses and dependencies](licensing.md) record
attribution, pinned revisions and distribution boundaries. Preserve applicable
copyright, license and attribution notices when reusing material. Distributing
an assembled design requires observing the terms of every included component;
keeping dependencies outside this source repository does not change their licenses.

Sound Blaster, Creative, Philips, MiSTer and other product or project names
identify compatibility references or platforms. This project is not affiliated
with, endorsed by or certified by their respective owners or upstream authors.

## Scope

The goal is to preserve card functions, PC-visible timing and relevant audio
response using an implementation appropriate to each FPGA. The peripheral uses
the host XT's bus, DMA, interrupts and audio backend rather than duplicating
machine infrastructure. It is not a complete schematic transcription or a
Sound Blaster Pro/16 implementation.

## Current status

| Area | Implementation and evidence |
|---|---|
| DSP and firmware | JT8051 with external ROM; Creative 2.02 and Anchor 2.01 compared in local simulation. The command-level prototype remains separate. |
| Firmware loading | Local 4/8 KiB store with length and CRC checks, protection while running, and reset held until loading completes. MiSTer HPS/SD/OSD adapter implemented and simulated. |
| Card interface | I/O, mailboxes, bidirectional DMA, IRQ and synchronous logical ISA adapter. |
| Sound generators | External OPL2 with bus waits; dual SAA1099 CMS audio and gameport support. |
| Capture and MIDI | ADC comparator and MCU UART with documented test coverage. |
| Audio | Analog reference and economy equivalent retained; compact PCM output with filtering, antialiasing, DC handling and volume before saturation. |
| Composition | `sb_card_production`: one JT8051, loadable firmware and a compile-time choice of audio path. |
| Boards | PCS86 MiSTer integration has passed fitting and timing checks on constrained paths. Board validation and EP4CE55 integration remain pending. |

The MiSTer integration connects the loader, bus, DMA1/IRQ3 and audio. It shares
one OPL2 and keeps PC Speaker volume independent. The donor core's compact build
used **32,842 ALMs, 496 RAM blocks and 77 DSP blocks**. Its tests, fitting,
timing and maintainer-reported listening results are recorded in the
[compact PCM provenance](compact-pcm.md). Those results describe that build;
[validation of the exported revision](submodule-validation.json) is recorded
separately. The compact output is not claimed to be bit-identical to the analog reference.

The [MiSTer I/O audit](mister-io-audit.md) identifies 54 endpoints inherited
from the base; platform follow-up is separate from peripheral validation.
The [board protocol](mister-board-validation.md) is prepared. See
[integration limits](mister-integration.md),
[audio timing and reset](audio-timing.md),
[project status](project-status.md) and the
[loader contract](firmware-store.md) for evidence and pending work.

[SBPROBE](dos-probe.md) is a project-authored, 786-byte 8086 diagnostic for
DSP reset, version and echo. It has been qualified locally with both firmware
profiles; execution inside DOS and on a board remains pending.

An earlier [MiSTer test delivery](mister-delivery-20261025.md) was an
internal, non-public package checked by readback; it is not a release artifact.
The host core has since gained external BIOS loading and compact PCM output.
This repository imports only the audio sources and their evidence; BIOS
loading remains the host core's responsibility.

## Architecture

```mermaid
flowchart LR
    XT["PC XT: bus, DMA and IRQ"] <--> SB["Card: DSP / JT8051"]
    ROM["Firmware selected at startup"] --> SB
    XT <--> OPL["One shared OPL2"]
    XT <--> CMS["Two Sorgelig SAA1099 cores"]
    SB --> AUDIO["Mixing and card response"]
    OPL --> AUDIO
    CMS --> AUDIO
    AUDIO --> BACKEND["Board audio backend"]
    IN["Platform input"] --> SB
```

This diagram describes the experimental MiSTer composition. Detailed circuit
models serve as validation references; they are not all instantiated in the
running hardware. An equivalent response must preserve relevant effects and
meet its documented error criteria.

## Build options

Board selection and audio path selection are independent. MiSTer and EP4CE55
can use the detailed path or a less expensive equivalent according to the
resource budget of the complete XT. Unselected alternatives should be excluded
from synthesis, rather than merely muted at runtime.

`sb_card_production` selects shared audio with `ECONOMY=1` and the reference
path with `ECONOMY=0`. The complete composition is qualified at **50 MHz**,
starting with MiSTer. The economy path retains precision, filters and samples
while sharing multipliers at the cost of additional latency.
See the [production contract and tests](production.md) and
[fidelity scope](../config/fidelity-scope.json).

MiSTer has `tools/stage_mister.py --audio equivalent|reference` and an isolated
build workflow. The EP4CE55/DeMiSTify adapter remains pending. SiDi and MiST have
not been active targets since 24 October 2026. MiSTer fitting measurements do
not establish that the design fits EP4CE55.

The Creative/Anchor firmware selector is separate: selection takes effect on
whole-system reset. DSP port reset retains the selected profile and IRAM.
See [profiles](profiles.md) and the [XT/card boundary](xt-target-boundary.md).

<a id="firmware-de-los-ensayos"></a>

## Test firmware

| Profile | Intel HEX file | SHA-256 of the complete file, with CRLF line endings |
|---|---|---|
| Creative DSP 2.02 | `sbv202.hex` | `993ff1e228433339b7f239cd8d147dfa9a258f73e4167bd6b9d3cf70a4693635` |
| Anchor 2.01, Snark Barker alternative | `sb.hex` | `2174ce7def44c6db44f81855e4332d05fb635b6ec55c1bad2ac688ce532ef29d` |

These hashes identify the textual Windows HEX files, including line endings,
not decoded binary images. They match the local inputs and the
[profile validation](profiles-validation.json).

- **Creative 2.02:** `sbv202.asm` from
  [schlae/sb-firmware](https://github.com/schlae/sb-firmware/tree/a45580807f0aaec4469977e6b8a9d32f060319c9).
  `sbv202.hex` was assembled locally with AS31, not downloaded as a prebuilt HEX.
- **Anchor 2.01:** `firmware/sb.hex` from
  [schlae/snark-barker](https://github.com/schlae/snark-barker/tree/56ed836bd18a120ae084216a1a2f9f8f1fc77076),
  used unchanged. Its image matches `anchor_modded.asm` in the sb-firmware revision above.

HEX files and disassemblies are excluded: permission to redistribute the
underlying firmware has not been established. Snark Barker's general CC BY-SA
declaration does not establish those underlying firmware rights. The
[license review](licensing.md), [firmware guide](firmware.md),
[provenance manifest](firmware-provenance.json) and
[MCU alternative](mcu-alternative.md) document inputs and comparisons.
Firmware identification and local testing do not grant redistribution rights.

## Getting started

With Python 3, Verilator 5.x and a C++ compiler/Make available, the basic test
does not require ROM or external references:

```powershell
python -X utf8 tools/simulate.py --output build/first-run --negative-controls
```

Use a new output directory. Results and hashes are written under
`build/first-run/`. This test covers the command-level prototype and its bus;
MCU and audio tests require additional dependencies. The [usage guide](usage.md)
describes tools and preparation.

## Repository layout

| Directory | Contents |
|---|---|
| `rtl/` | Peripheral, MCU compositions and project-authored audio blocks. |
| `tests/` | Testbenches and negative controls. |
| `tools/` | Simulation, analysis, local preparation and area synthesis. |
| `synth/` | Analysis & Synthesis projects, not final board projects. |
| `config/` | Selection contracts and scope definitions. |
| `docs/` | Guides, decisions, technical reports and hashed validation summaries. |
| `LICENSES/` | Additional license texts. |

`reference/`, `work/`, `build/`, `outputs/` and generated evidence traces are
local and excluded from Git. Validation summaries are retained; their presence
does not imply that the underlying traces are distributed here.
Manufacturer macromodels and downloaded tools are also excluded.
See the [contribution guide](contributing.md) before preparing changes.
