# Tarjeta Sound Blaster Pro 2 completa

19 de noviembre de 2026; revisado el 9 de diciembre de 2026. `rtl/card/sb_pro2_card.sv` une las piezas probadas
por separado. Simulación con el firmware 3.02 real y síntesis. **No hay prueba
en placa, no está integrada en ninguna máquina y no se ha comparado con una
tarjeta real.**

## Composición

| Bloque | Módulo | Base |
|---|---|---|
| Carga de la imagen del DSP | `sb_firmware_store` | el de la tarjeta 2.0, sin cambios |
| DSP | `sb_card_mcu` con `PRO2=1` y `sb_card_bridge` | firmware real, [cableado](dsp-302-ports.md) |
| Mezclador | `sb_pro_mixer` | comportamiento, [registros](ct1345-registers.md) |
| Reparto estéreo | `sb_pro_stereo` | comportamiento, [reparto](stereo-switch.md) |
| FM | `sb_pro_opl2` con JTOPL2 | OPL2 en lugar del OPL3 de la CT1600, desviación temporal (issue #10), [FM](opl2.md) |
| Puerto de juegos | `sb_gameport` | el de la tarjeta 2.0, sin cambios |
| Mezcla de salida | `sb_pro2_audio` | comportamiento, nuevo |

La tarjeta 2.0 (`sb_card_production`) no se toca y sigue en el repositorio.

## Puertos

| Puertos | Destino |
|---|---|
| base+0..base+3, base+8, base+9, 388h..38Bh | FM |
| base+4, base+5 | mezclador |
| base+6, base+A, base+C, base+E | DSP |
| 200h..207h | puerto de juegos, si está activado |

No hay CMS: la Pro 2 no lo lleva. La interfaz de CD-ROM (base+10h..13h) no
está implementada (issue #19).

El orden estéreo es el de Creative (primer byte tras un reinicio a la
izquierda) con `STEREO_FIRST_LEFT=1`, valor por defecto; el orden contrario
queda como parámetro para una futura opción de menú (issue #16).

## Mezcla de salida

`sb_pro2_audio` entrega dos canales de 16 bits a 48 kHz de media:

1. Voz: el código del DAC de cada canal pasa a 16 bits con signo; el
   interruptor de altavoz del DSP (D1h/D3h) la silencia.
2. Voz y FM se escalan cada una con su nivel del mezclador.
3. Se suman y se escalan con el nivel general.
4. Se satura a 16 bits.

Documentado por Creative: 0 = −46 dB, 7 = 0 dB, pasos de «unos 4 dB»; filtro
de salida paso bajo de 3,2 kHz, activo por defecto (0Eh, bit 5 a 0).

Lecturas mínimas, todas sin medida:

- **Curva de nivel** (issue #17). Se toma −46, −24, −20, −16, −12, −8, −4 y
  0 dB, que cumple las tres cifras de Creative.
- **Relación entre voz y FM** (issue #17): ganancia unidad para las dos. En
  la tarjeta real depende de la etapa analógica.
- **El interruptor de altavoz silencia solo la voz** (issue #17). En la
  tarjeta 2.0 corta el DAC; se mantiene eso.
- **Sin filtros** (issue #18). El bit de filtro de salida se guarda y se
  expone, pero el filtro de 3,2 kHz no se aplica. Lo mismo los filtros y la
  fuente de entrada.
- **Entrada de CD:** el audio de CD del anfitrión (16 bits estéreo,
  `cd_left`/`cd_right`) se toma en cada muestra de salida (valor retenido,
  sin filtro de remuestreo), se escala por el nivel de CD del registro 28h
  con la misma curva que voz y FM, se suma con ellas y pasa por el nivel
  maestro. El nivel de CD arranca en 0 (-46 dB), como los demás valores de
  reinicio de la guía de Creative: hasta que un programa del mezclador lo
  sube, el CD apenas se oye. Banco: `tests/sb_pro2_audio_cd_tb.sv` con
  `tools/test_pro2_audio_cd.py` (cuatro controles negativos).
- Línea y micrófono no tienen fuente (issue #18): sus niveles se guardan y
  se exponen.

## Resultado

```text
python tools/prepare_mcu.py --output build/mcu-deps
python tools/repack_jt8051_ucode.py --output build/mcu-packed
python tools/test_pro2_card.py --output build/pro2-card-r4 --firmware work/firmware-local/ct1341_v302.hex --negative-controls
PASS PRO2 CARD firmware=3.2 clock=50000000 checks=110
REJECTED voice-unmuted: speaker off
REJECTED no-master: master 6
REJECTED linear-levels: master 4
REJECTED mono-voice: stereo frame 0
REJECTED fm-one-side: FM on both sides at full level
REJECTED fm-a1-decoded: FM status at 38Ah
python tools/test_pro2_card.py --output build/pro2-card-80 --firmware work/firmware-local/ct1341_v302.hex --clock 80000000 --negative-controls
PASS PRO2 CARD firmware=3.2 clock=80000000 checks=110
```

Con `--clock 80000000` rechaza los mismos seis controles negativos. Desde el
9 de diciembre de 2026 el silencio de voz entra en la mezcla un ciclo de
reloj más tarde (etapa de registro, [temporización](card-timing.md)).

Desde el 10 de diciembre de 2026 las pruebas de la tarjeta Pro 2 usan por
defecto la tabla de microcódigo empaquetada (`build/mcu-packed`, ver
[microcódigo del JT8051](#microcódigo-del-jt8051-en-bloques-de-memoria)) y
la RAM interna inferida; los resultados son los mismos, 110 comprobaciones
y los seis controles rechazados a 50 y a 80 MHz.

La imagen se carga por el puerto de carga de la propia tarjeta, con su CRC.
La prueba cubre:

- el mapa de puertos del conjunto;
- lo que ve una rutina de detección: reset y versión 3.02 del DSP, estado 06h
  del FM (OPL2) y su detección por temporizador en todos sus puertos, valores
  de reset del mezclador, botones del puerto de juegos;
- niveles de voz: silencio con el altavoz apagado, muestra exacta a nivel
  máximo y cada nivel contra su atenuación en decibelios (calculada en la
  prueba, no con la tabla del RTL; tolerancia del 1 %);
- voz estéreo con el procedimiento completo de Creative, hasta la salida;
- FM (mono) en los dos canales y con niveles distintos por canal;
- suma de voz y FM, y el nivel general sobre la suma (niveles FM medidos
  contra el pico de la propia nota, tolerancia del 3 %);
- que el altavoz apagado no corta el FM;
- conversión directa de entrada;
- tarjeta desactivada: fuera del bus y en silencio.

Demuestra que los bloques encajan y que los niveles siguen la curva elegida.
No demuestra que la curva, el reparto estéreo ni el timbre sean los de una
CT1600.

## Síntesis

Quartus Prime 21.1.0 Lite, solo Analysis & Synthesis, tarjeta completa con
memoria de firmware Intel (`synth/pro2_card_area.tcl cv`), 9 de diciembre de
2026, con JTOPL2. Sin ajuste ni temporización.

| Destino | Lógica | Registros | Memoria | Multiplicadores |
|---|---|---|---|---|
| Cyclone V (5CSEBA6U23I7) | 3.557 ALM estimados, 5.179 ALUT | 2.452 | 72.653 bits | 9 bloques DSP |

Reparto en Cyclone V: microcontrolador del DSP con su RAM interna 3.460 ALUT,
1.432 registros y 1 bloque DSP; FM (adaptador y JTOPL2) 981 ALUT, 593
registros, 7.117 bits y 2 bloques DSP; mezcla de salida 266 ALUT y 6 bloques
DSP; mezclador 124 ALUT y 48 registros; memoria del firmware 65.536 bits.
Sin avisos críticos.

### Estimación de temporización a 80 MHz

`synth/pro2_card_area.tcl cv timing 80`: la tarjeta sola, con `CLOCK_HZ` de
80 MHz, todos los puertos como patillas virtuales, un único reloj de
12,5 ns, ajuste y Timing Analyzer de Quartus 21.1, con las restricciones
multiciclo de las habilitaciones de reloj
(`synth/sb_pro2_card_constraints.tcl`). Es una **estimación de síntesis y
temporización** de la tarjeta aislada: sin núcleo anfitrión, sin patillas
reales y sin el marco de MiSTer. No es un ajuste de MiSTer ni una prueba en
placa. Justificación de cada restricción y resultado por esquina en
[temporización](card-timing.md).

| Medida | Valor |
|---|---|
| Ajuste | 3.583 ALM, 2.467 registros, 72.653 bits en 17 bloques M10K, 9 bloques DSP |
| Peor holgura de preparación | +2,034 ns (lenta, −40 °C); +2,206 ns (lenta, 100 °C) |
| Peor holgura de retención | +0,125 ns (rápida, −40 °C) |
| Recuperación, eliminación, ancho de pulso | todas positivas; TNS 0 en todas las esquinas |

Lectura: con las restricciones, **la tarjeta aislada cumple 80 MHz** en las
cuatro esquinas. Sin ellas, Fmax era 40,08 MHz (issue #20): casi todo el
déficit estaba dentro del JT8051, que solo avanza con su habilitación de
12 MHz. Pendiente: la comprobación dentro del núcleo anfitrión.

### Microcódigo del JT8051 en bloques de memoria

El `jt8051.vh` que genera jtframe lee una tabla de 32768×48 bits de forma
combinacional desde `uaddr`; en una FPGA esa tabla se construye con lógica
(issue #34). `tools/repack_jt8051_ucode.py` genera, a partir de las tablas
generadas y sin tocar los seis ficheros HDL de Jotego, un `jt8051.vh`
derivado y `jt8051_packed.uc`:

- la tabla guarda solo las 3.001 filas que el secuenciador de
  `jt8051_ctrl.v` puede alcanzar desde el reinicio con cualquier código de
  operación e interrupción, en su orden, y una sola vez cada tramo repetido:
  1.509 filas en una ROM de 2048×48;
- el include lleva una dirección empaquetada junto a `uaddr` y lee la ROM en
  la dirección **siguiente** en el mismo flanco que carga `uaddr`: la palabra
  de microcódigo de cada micropaso es la misma y llega en el mismo ciclo;
- la tabla de código de operación a primera fila queda en lógica; las
  entradas de subrutina e interrupción son constantes;
- tras un reinicio, la fila de la dirección de reinicio se presenta como
  constante hasta el primer flanco con habilitación: `rst` solo llega a
  registros, como en el original, y no a la dirección ni a la habilitación
  de la ROM (en el núcleo anfitrión `rst` sale combinacionalmente del bus
  durante la escritura del puerto de reinicio del DSP).

Es un parche local de ficheros generados de un núcleo GPL-3.0-or-later de
Jotego; autoría, licencia, hashes de origen y de resultado están en
`config/jt8051-dependency.json` (`core_modified: true`). Diferencia
conocida: antes del primer reinicio la ROM en bloque entrega una palabra a
cero en lugar de la fila de la dirección 0.

Comprobación: el propio script recorre a la vez los dos secuenciadores por
todos los estados alcanzables (7.737) y falla si alguna palabra difiere;
`tools/test_jt8051_ucode.py` compila `jt8051_ctrl.v` con cada tabla y los
compara ciclo a ciclo con códigos, interrupciones, habilitaciones y reinicios
al azar:

```text
python tools/test_jt8051_ucode.py --output build/ucode-r1 --negative-controls
PASS JT8051 UCODE clocks=1200000 enables=667777 opcodes=256 interrupts=15058 resets=87
REJECTED table-row: microcode word differs
REJECTED reset-row: microcode word differs
REJECTED reset-row-kept: microcode word differs
REJECTED opcode-entry: microcode word differs
REJECTED read-one-clock-late: microcode word differs
REJECTED return-address: microcode word differs
```

Síntesis de la tarjeta (`synth/pro2_card_area.tcl cv`, solo Analysis &
Synthesis, 10 de diciembre de 2026), con la entrada de CD:

| Estado | ALM estimados | ALUT | Registros | Memoria |
|---|---|---|---|---|
| antes | 3.575 | 5.209 | 2.489 | 72.653 bits |
| RAM interna inferida (issue #31) | 3.045 | 4.729 | 1.458 | 73.677 bits |
| y microcódigo empaquetado (issue #34) | 2.325 | 3.695 | 1.451 | 167.885 bits |

`jt8051_ctrl`: de 1.176 ALUT a 135 ALUT y 94.208 bits (10 bloques M10K);
`sb_mcu_iram`: de 516 ALUT y 1.040 registros a 28 ALUT, 9 registros y
1.024 bits. Ajuste de la tarjeta sola a 80 MHz: 2.433 ALM y 28 bloques
M10K, todas las esquinas con holgura positiva
([temporización](card-timing.md)). Sin ajuste en el núcleo anfitrión ni
prueba en placa en este repositorio.

Antes, con el OPL3: 3.901 ALM estimados, 5.712 ALUT, 2.661 registros,
73.393 bits y 8 bloques DSP; en Cyclone IV E (EP4CE55F23C8) 13.445 elementos
lógicos. Cyclone IV E no se ha repetido con JTOPL2.

## Lo que falta

- Filtro de salida y filtros de entrada (issue #18).
- Fuentes de línea y micrófono, y la selección de entrada para grabar
  (issue #18).
- Reparto de canales en la grabación estéreo.
- Interfaz de CD-ROM (issue #19).
- Integración en una máquina, con su ajuste y temporización.
- Todo lo que solo resuelve una tarjeta real: curva de nivel, reparto estéreo,
  balance entre voz y FM, respuesta de los filtros.
