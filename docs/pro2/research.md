# Material público para la Sound Blaster Pro 2

18 de noviembre de 2026; revisado el 9 de diciembre de 2026. Resumen de una
búsqueda propia. Distingue lo leído directamente de lo que solo se conoce por
terceros. El expediente completo (informe, notas y procedencia) está en la
biblioteca local del proyecto, no en este repositorio.

Regla de este proyecto: no se usan como fuente núcleos ni emuladores de otras
personas. Donde la documentación de Creative no llega se elige la lectura
mínima y se abre una issue.

## Firmware del DSP

- El DSP de las dos Pro es el CT1341: familia 8051, ROM de máscara de 4 KiB.
  Fuente: listas de chips de DOS Days (fiabilidad media) y el propio
  desensamblado.
- Versión 3.02: desensamblado comentado en el repositorio
  [S95Sedan/CT1741_DSP](https://github.com/S95Sedan/CT1741_DSP)
  (`assembly/v302_4k_4701c5fc.asm`, leído). El binario se publicó como adjunto
  en el hilo de Vogons
  [The Soundblaster DSP project](https://www.vogons.org/viewtopic.php?t=48732&start=20),
  mensaje de Maelgrum del 21 de marzo de 2022 (leído en una copia archivada).
  No consta quién extrajo la ROM ni cómo.
- Versiones 3.00 y 3.01: no se ha encontrado ningún volcado.
- No se ha comprobado que el desensamblado reensamble a la imagen binaria.

## Hardware

- No se ha encontrado ningún esquema de la CT1330 ni de la CT1600, ni hoja de
  datos, patillaje o medidas del CT1345 o del CT1336.
- Documento de referencia: *Sound Blaster Series Hardware Programming Guide*
  de Creative (1993-1996): diagrama de bloques, mapa de registros del
  mezclador, procedimiento de estéreo y tablas de frecuencias.
- Sobre la relectura de los registros del mezclador (bits sin documentar,
  espejos, alcance del reset) no hay documentación de Creative: el modelo usa
  lecturas mínimas ([registros](ct1345-registers.md), issues #12, #13 y #14).

## Lecturas abiertas

| Asunto | Documentado (Creative) | Lectura del modelo |
|---|---|---|
| Orden de canales en estéreo | el primer byte va a la izquierda | así, con el orden contrario como parámetro (issue #16) |
| Qué alterna y qué reinicia el reparto | nada | pulso de DMA por muestra; reinicio al escribir 0Eh o al reiniciar el mezclador (issue #15) |
| Corte del filtro de salida | 3,2 kHz | registrado; el filtro no se aplica (issue #18) |
| Curva de volumen | de −46 a 0 dB en pasos de unos 4 dB | −46, −24, −20, −16, −12, −8, −4, 0 dB (issue #17) |

## FM

- La CT1600 lleva un YMF262 (OPL3). De momento la tarjeta usa un OPL2,
  JTOPL2 de Jose Tejada Gomez (GPL-3.0-or-later), como desviación temporal
  ([FM OPL2](opl2.md), issue #10). El bloque OPL3 aislado, con
  [gtaylormb/opl3_fpga](https://github.com/gtaylormb/opl3_fpga) de Greg
  Taylor (LGPL-3.0-or-later), sigue fuera de la tarjeta ([FM OPL3](opl3.md)).
- No hay publicada una validación bit a bit de ningún núcleo abierto contra
  un YM3812 o un YMF262 real.

## Límites de esta búsqueda

Vogons no admitió lecturas automáticas: lo que procede de allí, salvo el
mensaje citado, se conoce por fragmentos de buscador. No se consultaron The
Retro Web, archive.org ni el expediente de la FCC.
