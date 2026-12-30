# Notices and attribution

palimSoundBlasterPro2 is an independent Palimbit FPGA sound peripheral. Its
electrical reference is [Snark Barker by Eric Schlaepfer (TubeTime)](https://github.com/schlae/snark-barker).
Sound Blaster, Creative, Philips, SiDi, MiST and MiSTer identify compatibility
references or platforms; they do not imply affiliation, endorsement or certification.

## External cores and references

- **SAA1099 CMS:** Sorgelig, copyright 2016–2019. The upstream header credits
  `SAA1099.v` by Miguel Angel Rodriguez Jodar and SAASound by Dave Hooper.
  The card uses two unmodified instances from
  [SAM-Coupe_MiSTer](https://github.com/MiSTer-devel/SAM-Coupe_MiSTer/blob/9888045b41b0a9a51cf6a1c56dc7fde6d3e9d264/rtl/saa1099.sv),
  under GPL-2.0-or-later. The wrapper is project-authored; it does not replace
  upstream authorship. Revision and hashes: [CMS manifest](docs/cms-dependency.json).
- **JT8051:** Jose Tejada Gomez (Jotego), JTCORES, GPL-3.0-or-later. The HDL
  files are consumed unmodified from [jotego/jtcores](https://github.com/jotego/jtcores).
  For the Sound Blaster Pro 2 card, the generated microcode include and table
  are replaced by a packed form of the same rows, made by
  `tools/repack_jt8051_ucode.py` (a local modification, GPL-3.0-or-later; the
  microcode remains Jotego's). Revision, source records and the record of that
  modification: [JT8051 manifest](config/jt8051-dependency.json).
- **OPL2:** Greg Taylor, [gtaylormb/opl2_fpga](https://github.com/gtaylormb/opl2_fpga/tree/e1abf4b83052be781d74b2e3e4c76bc641d7328e).
- **JTOPL2 (Sound Blaster Pro 2 card FM):** Jose Tejada Gomez (Jotego),
  [jotego/jtopl](https://github.com/jotego/jtopl) revision
  `7ac0c819ad274e208206f2acccbbde80aa06ed1a`, GPL-3.0-or-later. Bundled
  unmodified in `rtl/jtopl` with its original per-file notices and its
  `LICENSE`. Hashes: [JTOPL2 manifest](config/jtopl2-dependency.json). The
  port adapter `rtl/opl/sb_pro_opl2.sv` is project-authored.
- **OPL3 (isolated Sound Blaster Pro 2 block, not in the card):** Greg Taylor, [gtaylormb/opl3_fpga](https://github.com/gtaylormb/opl3_fpga/tree/491a4dc9bb25c33e0183caaf683102b9ce273bc1), LGPL-3.0-or-later; not bundled, prepared by `tools/prepare_opl3.py`.
  Its headers also credit Robson Cozendey (Java OPL3) and Steffen Ohrendorf (C++ OPL3).
  Reviewed synthesizer files specify LGPL-3.0-or-later. The external preparation
  used in tests includes earlier adaptations; its existing interface/timer
  adapter specifies GPL-3.0-or-later. [Origin and adaptations](docs/opl.md).
- **Snark Barker:** Eric Schlaepfer (TubeTime). The reference project's README
  declares CC BY-SA 4.0. Hardware reference material and DSP firmware are not
  bundled or relicensed here. See the [reference inventory](docs/reference-inventory.json)
  and [firmware rights review](docs/licensing.md).

External cores are obtained separately and retain their own notices. The
Palimbit project name and root license do not imply ownership of or relicense
those cores. Retain applicable upstream notices and comply with the licenses
of included components when distributing an assembled design.

## Project code and adapted PCM

The project's own files are licensed GPL-3.0-or-later: [LICENSE](LICENSE)
(GPL version 3, or a later version as specified per file). Until
9 December 2026 most original modules, tools and tests carried MIT notices;
they now carry GPL-3.0-or-later notices. Files that keep an MIT notice (the
compact PCM adaptations below) are governed by [LICENSES/MIT.txt](LICENSES/MIT.txt).
Dated documents under `docs/` and validation records describe the files and
license wording of their time; they are kept as written and do not state the
current terms.

Compact output modules and tests are adapted from the MIT-licensed
`pcs86_card_audio_pcm.sv`, `pcs86_card_pcm_output.sv` and their testbenches in
Palimbit/OlivettiPCS86, commit `49ba3189dc6f9819de251aaa0f8ae1b090c6faa1`.
[Compact PCM provenance](docs/compact-pcm.md) records origins, hashes and renames.
Per-file notices and existing GPL composition licenses are retained.

## Distributing bitstreams

A synthesized bitstream (for example a MiSTer RBF) that includes JT8051 or the
GPL compositions is a combined work under GPL-3.0-or-later. Whoever distributes
it must offer the complete corresponding source, including the host core and
build scripts, and must not embed BIOS, DSP firmware or other material whose
redistribution rights have not been established. This repository does not
publish bitstreams.

## Excluded material

Apart from JTOPL2 in `rtl/jtopl`, this source repository does not bundle
external HDL. It does not bundle BIOS or DSP firmware,
original reference projects, manufacturer macromodels or downloaded tools.
The Creative and Anchor firmware used in local tests is not project-authored;
permission to redistribute it has not been established. Attribution alone does
not grant firmware redistribution rights.

[Licenses and dependencies](docs/licensing.md) identifies revisions, attribution
and distribution boundaries. These notices supplement, rather than replace,
upstream copyright and license notices.
