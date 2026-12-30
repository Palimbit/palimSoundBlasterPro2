# Sound Blaster Pro 2 (CT1600): alcance y estado

18 de noviembre de 2026; estado revisado el 9 de diciembre de 2026. Este
repositorio partió del árbol de la tarjeta Sound Blaster 2.0
(`Palimbit/SoundBlaster`, commit `b385cf2`) sin su historial. Hoy contiene,
además de la tarjeta 2.0, una tarjeta Pro 2 completa
(`rtl/card/sb_pro2_card.sv`), **probada en simulación y sintetizada; no
integrada en ninguna máquina, sin prueba en placa y sin comparar con una
tarjeta real**. La documentación fuera de `docs/pro2/` sigue describiendo la
tarjeta 2.0.

## Objetivo

Una tarjeta compatible con la Sound Blaster Pro 2 (CT1600): DSP 3.02 con su
firmware real, FM OPL3, mezclador CT1345 y PCM estéreo. La Pro 1 (CT1330, dos
OPL2) queda fuera: no consta ningún volcado público de su firmware 3.00/3.01.

## Estado por bloque

| Bloque | Estado | Base |
|---|---|---|
| Microcontrolador del DSP | hecho (JT8051, sin cambios) | el CT1341 es un 8051 con 4 KiB de ROM |
| Puente DSP–bus | hecho, con el cableado Pro 2 | firmware 3.02 real, ver [patillas](dsp-302-pins.md) y [cableado](dsp-302-ports.md) |
| Carga de firmware | hecho, sin cambios | imagen de 4 KiB aportada por el usuario |
| Grabación | hecho en simulación | lectura directa de un ADC (P2.4 y P1); sin reparto estéreo de entrada |
| FM | **desviación temporal**: OPL2 (JTOPL2) en lugar del OPL3 (issue #10) | [FM OPL2](opl2.md); el bloque OPL3 aislado sigue en [FM OPL3](opl3.md) |
| Mezclador CT1345 | registros hechos | documentado por Creative y lecturas mínimas, [registros](ct1345-registers.md) |
| PCM estéreo | hecho | orden de Creative, [reparto](stereo-switch.md) |
| Mezcla de salida | hecha, digital | curva elegida, sin filtros, [tarjeta](card.md) |
| Filtros, entradas CD/línea/micrófono | no hechos (issue #18) | |
| Interfaz de CD-ROM | no hecha (issue #19) | |
| Tarjeta pequeña (`sb_pro2_compact_card`) | hecha en simulación y síntesis | el mismo puente, mezclador, reparto y FM con `palim_mcs51`, [tarjeta pequeña](compact-card.md) |

## Límite de fidelidad

La tarjeta 2.0 se apoya en un esquema (Snark Barker). Para la CT1600 no hay
esquema público ni hoja de datos del CT1345. El DSP es el firmware real; el
mezclador, el reparto de canales y la mezcla siguen la guía de programación
de Creative donde es explícita y una lectura mínima declarada donde no lo es
(issues #12 a #17). No se usan como fuente núcleos ni emuladores de otras
personas. Ver [material disponible](research.md).

## Hecho y pendiente

1. Hecho en simulación: el firmware 3.02 arranca sobre el puente sin cambios
   de RTL ([primera simulación](dsp-302-boot.md)).
2. Hecho en simulación y síntesis: P2.2, P2.3, lectura de ADC por P2.4,
   A0h/A8h, 9xh y grabación por DMA ([cableado](dsp-302-ports.md)).
3. Hecho en simulación: registros del mezclador ([registros](ct1345-registers.md)).
4. Hecho en simulación con el firmware real: reparto de canales
   ([reparto](stereo-switch.md)).
5. Hecho en simulación: FM con OPL2 como desviación temporal ([FM](opl2.md)).
   Pendiente: volver al OPL3 (issue #10).
6. Hecho en simulación y síntesis: tarjeta completa con mezcla estéreo y
   niveles ([tarjeta](card.md)). Pendiente: filtros y entradas (issue #18),
   CD-ROM (issue #19).
7. Pendiente: integración en una máquina de MiSTer y pruebas en placa.

Cada paso lleva su simulación y, cuando toca RTL sintetizable, su síntesis.

## Firmware

El firmware 3.02 es código de Creative Technology sin licencia de
distribución. No se incluye en Git; se carga de un fichero local, como el
2.02. Identificación de la imagen usada en el desarrollo: 4.096 bytes, CRC32
`4701c5fc`, SHA-256
`796cfa6a173b2c1db9dcb644bf655657b1447177f011586bfa59022f51343605`.
