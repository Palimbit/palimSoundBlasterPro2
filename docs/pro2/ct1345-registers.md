# Mezclador CT1345: registros vistos desde el PC

19 de noviembre de 2026; revisado el 9 de diciembre de 2026. `rtl/card/sb_pro_mixer.sv`
es un modelo **de comportamiento** del banco de registros. No hay esquema,
hoja de datos, decapado ni medidas del chip (ver [material disponible](research.md)).
Este módulo solo guarda registros: no aplica ganancia ni filtros.

La única fuente es la *Sound Blaster Series Hardware Programming Guide* de
Creative. Donde la guía no dice nada se elige la **lectura mínima**: solo
existe lo documentado, lo demás no guarda nada y se lee con un valor fijo.
Cada lectura mínima es desconocida y tiene su issue abierta.

## Lo documentado por Creative

| Comportamiento | Fuente |
|---|---|
| Puertos base+4 (índice) y base+5 (dato) | guía de Creative, cap. 4 |
| Mapa: 00h reset; 04h voz; 0Ah micrófono; 0Ch control de entrada; 0Eh control de salida; 22h general; 26h FM; 28h CD; 2Eh línea | guía de Creative, p. 4-7 |
| Tres bits por canal en los volúmenes (7:5 izquierda, 3:1 derecha); dos en el micrófono (2:1) | guía de Creative, cap. 4 |
| 0Ch: bit 5 filtro de entrada (1 = puenteado), bit 3 corte (0 = 3,2 kHz, 1 = 8,8 kHz), bits 2:1 fuente (0 o 2 micrófono, 1 CD, 3 línea) | guía de Creative, p. 4-8 |
| 0Eh: bit 5 filtro de salida (1 = puenteado), bit 1 estéreo | guía de Creative, pp. 4-6 y 4-9 |
| Valores tras reset: voz, general y FM a 4; CD, línea y micrófono a 0; entrada micrófono; filtros activos; mono | guía de Creative, cap. 4 |
| Escribir en 00h reinicia el mezclador | guía de Creative, p. 4-7 |

## Lecturas mínimas (desconocidas)

| Lectura | Qué hace el modelo | Issue |
|---|---|---|
| Bits no documentados de 0Ah, 0Ch y 0Eh | no se guardan y se leen 0 | #12 |
| Bits 4 y 0 de los volúmenes | no se guardan y se leen 0 | #12 |
| Decodificación del índice | los 8 bits completos; ningún índice responde por otro (sin espejos) | #13 |
| Índices sin registro (todos salvo los nueve del mapa; 00h también al leerlo) | no guardan nada y se leen FFh | #13 |
| Puerto de índice (base+4) | se lee FFh; Creative lo da como solo escritura | #13 |
| Qué reinicia el mezclador | solo la escritura en 00h (cualquier valor) y el reset de la máquina; el reset del DSP (base+6) no | #14 |
| Índice tras un reset del mezclador | se conserva entre accesos y no lo cambia el reset del mezclador | #14 |

Con estos valores, tras un reset se lee 88h en 04h, 22h y 26h, y 00h en 0Ah,
0Ch, 0Eh, 28h y 2Eh.

## Resultado

```text
python tools/test_pro_mixer.py --output build/pro-mixer-r5 --negative-controls
PASS PRO MIXER REGISTERS checks=149
REJECTED stuck-bits: power-on: index 04 read
REJECTED output-extra-bits: power-on: index 0e read
REJECTED bit4-mirror: no mirror 1Eh
REJECTED mirror-reset: 01h writes nothing
REJECTED empty-reads-zero: no mirror 0Fh
REJECTED no-reset: reset at 00h
```

La prueba comprueba el modelo contra estas dos tablas: valores tras reset,
bits guardados y leídos de cada registro, ausencia de espejos, 21 índices sin
registro (no guardan, no reinician y se leen FFh), reset solo por 00h, índice
conservado y desactivación. No lo compara con una tarjeta real.

## Síntesis

Quartus Prime 21.1.0 Lite, solo Analysis & Synthesis, módulo aislado
(`synth/pro_mixer_area.tcl`). Cifras **anteriores** a la decodificación
completa del índice (9 de diciembre de 2026); no se han repetido para el
módulo aislado. La tarjeta completa sí está sintetizada de nuevo
([tarjeta](card.md)).

| Destino | Lógica | Registros |
|---|---|---|
| Cyclone V (5CSEBA6U23I7) | 102 ALM estimados, 151 ALUT | 45 |
| Cyclone IV E (EP4CE55F23C8) | 189 elementos lógicos | 45 |

## Lo que falta

- Que los registros de entrada hagan algo: selección de entrada y filtros
  (issue #18).
- El filtro de salida: Creative da un paso bajo de 3,2 kHz; no está aplicado
  (issue #18).
- Confirmar las lecturas mínimas con una tarjeta real (issues #12, #13, #14).
