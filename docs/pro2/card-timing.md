# Temporización de la tarjeta Pro 2 a 80 MHz

9 de diciembre de 2026 (issue #20). Restricciones multiciclo de la tarjeta
(`synth/sb_pro2_card_constraints.tcl`), su justificación y lo que queda en
análisis de un solo ciclo. **Estimación de síntesis y temporización de la
tarjeta aislada**; no es un ajuste de MiSTer ni una prueba en placa. La
simulación se cuenta aparte, en [la tarjeta](card.md).

## Uso

Desde el SDC del núcleo anfitrión, después de `create_clock`:

```tcl
source <repositorio>/synth/sb_pro2_card_constraints.tcl
sb_pro2_card_multicycle "*|sb_pro2_card:sound|" 80000000
```

El primer argumento es la jerarquía hasta la instancia de la tarjeta, con la
barra final (vacío si la tarjeta es el nivel superior); el segundo, el
`CLOCK_HZ` de la tarjeta. El procedimiento falla si no encuentra registros:
así no se pierden en silencio las restricciones si cambian los nombres.

## Criterio

Una restricción multiciclo de preparación N (retención N−1) entre un registro
A y un registro B es válida si, cuando A cambia en un flanco c, B no captura
nada que dependa de ese cambio antes del flanco c+N. Eso se cumple si:

1. A solo cambia en flancos con la habilitación activa, o toma un valor
   constante (reinicio) en flancos en que la habilitación está inactiva;
2. B solo captura datos de A en flancos con la habilitación activa; en los
   demás conserva su valor o carga una constante que no depende de A;
3. dos flancos con la habilitación activa están separados al menos N ciclos,
   también después de un reinicio.

Las señales que deciden si hay captura (la propia habilitación, el reinicio,
la limpieza de la RAM interna, el estado de la carga de firmware) no entran
en ninguna restricción: se analizan en un solo ciclo.

## Microcontrolador del DSP (JT8051)

Habilitación: `cen` de `sb_card_mcu`, un acumulador de fase de 32 bits que
produce 12 MHz de media a partir de `CLOCK_HZ`:
`cen = !rst && phase >= CLOCK_HZ-12 MHz`.

**Separación (3).** Tras un pulso, la fase queda en [0, 12 MHz) y crece
12 MHz por ciclo; el siguiente pulso llega como pronto
`floor(CLOCK_HZ/12 MHz)` ciclos después: 6 a 80 MHz, 4 a 50 MHz. Con `rst`
la fase vuelve a 0 y `cen` vale 0; el primer pulso tras el reinicio llega
7 ciclos después a 80 MHz. N = `floor(CLOCK_HZ/12 MHz)`; el procedimiento
rechaza N < 2 (el propio JT8051 exige un ciclo libre entre pulsos).

**Registros (1 y 2).** En la revisión fijada (`config/jt8051-dependency.json`)
todos los procesos con reloj de `jt8051_ctrl`, `jt8051_regs`,
`jt8051_periph` y `jt8051_serial` tienen la forma
`if (rst) <constantes> else if (cen) ...`. El único otro proceso con reloj,
en `jt8051.v`, solo existe con `SIMULATION`. La tabla de microcódigo
empaquetada (`tools/repack_jt8051_ucode.py`, issue #34) es una ROM síncrona
en bloques M10K dentro de `jt8051_ctrl`: sus registros de dirección cargan
solo con `cen`, y `rst` no entra en su dirección (tras un reinicio la fila
de la dirección de reinicio sale como constante hasta el primer `cen`, bajo
un registro que `rst` pone a 1, igual que carga `uaddr`); quedan bajo el
patrón `jt8051:cpu|*` de la restricción. Los
duplicados que crea Quartus (`~_Duplicate`, registros de entrada de los
bloques DSP) conservan la habilitación.

Fuera del JT8051, y dentro de la restricción:

| Registros | Cuándo capturan |
|---|---|
| `sb_mcu_iram`: la memoria `storage` (bloque de RAM inferido, con sus registros de entrada), `read` y `read_valid` | con `cen`; durante la limpieza en frío la memoria carga 0 en cada ciclo desde `clear_address`, y entonces `rst` mantiene parado el JT8051 |
| `xread_q` de `sb_card_mcu` | solo con `cen` |
| registros de entrada de la memoria de firmware (`altsyncram`) | `clocken0` = `cen` con el microcontrolador en marcha; durante la carga, la dirección es la de carga y no depende del JT8051 |

Salida de la memoria de firmware hacia el JT8051: cambia en flancos con `cen`
o durante la carga. Durante la carga la tarjeta fuerza el byte de ROM a FFh
(`mcu_reset`), y al terminar el JT8051 sigue en reinicio mientras se limpia
la RAM interna (128 ciclos) y 7 ciclos más hasta el primer `cen`.

Restricciones: preparación N y retención N−1 entre todos esos registros, en
los dos sentidos con la memoria de firmware.

**Queda en un ciclo**, a propósito: `phase` y `cen`; `rst` (reinicio del
puente o limpieza de la RAM interna); `clear_address` y `clearing`; el puente
(`sb_card_bridge`), que captura en cualquier ciclo según el bus y mira los
puertos P1 a P3; el reparto estéreo, que toma P1 y el pulso de lectura MOVX;
y el control de la memoria de firmware.

## FM (JTOPL2)

Habilitación de operador: `cenop` de `jtopl_div`, un registro que vale 1 un
ciclo de cada cuatro pulsos del reloj del chip (3,58 MHz, 315/88 MHz). Dos
pulsos de `cenop` están separados al menos cuatro ciclos para cualquier
`CLOCK_HZ` (88 a 80 MHz). Se usa N = 2, el mínimo que hace falta, válido
para cualquier reloj.

Registros dentro de la restricción, todos solo con `if (cenop)` y sin
reinicio en síntesis: el contador de ranuras (`jtopl_slot_cnt`, conectado a
`cenop` a través de `jtopl_reg`), el operador (`jtopl_op` con sus registros de
desplazamiento) y el acumulador de salida (`jtopl_single_acc`).

**Queda en un ciclo:** el resto de JTOPL2. Hay registros que no dependen solo
de `cenop`: `hh` y `tc` de `jtopl_pg` capturan en cada ciclo mientras su
ranura está activa, y la escritura de registros, temporizadores, LFO y
estado tienen sus propias condiciones o reinicio asíncrono.

## Etapas de registro de la tarjeta

- **Memoria de firmware → mezcla de salida.** El camino era
  `bank_valid` → `mcu_reset` → silencio de voz → multiplicación de nivel.
  `sb_pro2_audio` registra ahora el silencio (`muted`) antes de escalar la
  voz: el silencio llega un ciclo de reloj más tarde, sin efecto a 48 kHz.
- **Microcontrolador → memoria de firmware.** Es la dirección de ROM que la
  memoria registra con `cen`: un camino entre registros con la misma
  habilitación, cubierto por la restricción. Una etapa más cambiaría el
  instante de lectura del programa respecto al ciclo de máquina del JT8051, o
  movería el mismo camino a un registro que captura en cada ciclo; no se
  añade.

## Resultado

`synth/pro2_card_area.tcl cv timing 80` y después
`synth/pro2_card_timing_report.tcl`: la tarjeta sola, `CLOCK_HZ` de 80 MHz,
todos los puertos como patillas virtuales, un reloj de 12,5 ns, Quartus Prime
21.1.0 Lite, 5CSEBA6U23I7, 9 de diciembre de 2026. Restricciones aplicadas a
1.393 registros del microcontrolador, 256 registros de entrada de la memoria
de firmware y 329 registros del FM; N = 6 para el microcontrolador.

| Esquina | Preparación | Retención | Recuperación | Eliminación | Ancho de pulso |
|---|---|---|---|---|---|
| lenta, 1100 mV, 100 °C | +2,206 ns | +0,261 ns | +6,307 ns | +2,726 ns | +4,836 ns |
| lenta, 1100 mV, −40 °C | +2,034 ns | +0,252 ns | +6,626 ns | +2,549 ns | +4,788 ns |
| rápida, 1100 mV, 100 °C | +7,316 ns | +0,139 ns | +8,953 ns | +1,446 ns | +5,159 ns |
| rápida, 1100 mV, −40 °C | +7,957 ns | +0,125 ns | +9,555 ns | +1,190 ns | +5,160 ns |

TNS 0 en todas. Fmax con las restricciones: 97,14 MHz (lenta, 100 °C) y
95,55 MHz (lenta, −40 °C). Ajuste: 3.583 ALM, 2.467 registros, 72.653 bits
en 17 bloques M10K, 9 bloques DSP.

Peor holgura de preparación por bloques (lenta, 100 °C): FM interno
+2,206 ns (camino en un ciclo), mezclador → mezcla de salida +2,717 ns,
microcontrolador → RAM interna +3,308 ns, memoria de firmware → RAM interna
+3,479 ns; memoria de firmware → mezcla de salida +8,689 ns.

Antes, sin restricciones ni la etapa de silencio: Fmax 40,08 MHz, holgura
−12,453 ns (issue #20).

### 10 de diciembre de 2026: microcódigo y RAM interna en M10K

Mismo procedimiento, con la tabla de microcódigo empaquetada (issue #34) y
la RAM interna inferida (issue #31). Restricciones aplicadas a 502
registros del microcontrolador (los bloques de memoria cuentan por sus
registros de entrada), 256 de la memoria de firmware y 337 del FM; N = 6.

| Esquina | Preparación | Retención | Recuperación | Eliminación | Ancho de pulso |
|---|---|---|---|---|---|
| lenta, 1100 mV, 100 °C | +2,510 ns | +0,382 ns | +6,888 ns | +2,020 ns | +4,823 ns |
| lenta, 1100 mV, −40 °C | +2,044 ns | +0,302 ns | +7,056 ns | +1,896 ns | +4,778 ns |
| rápida, 1100 mV, 100 °C | +7,324 ns | +0,178 ns | +9,357 ns | +0,961 ns | +5,152 ns |
| rápida, 1100 mV, −40 °C | +7,997 ns | +0,155 ns | +9,862 ns | +0,812 ns | +5,153 ns |

Ajuste: 2.433 ALM, 1.472 registros, 167.885 bits en 28 bloques M10K (10 de
la tabla de microcódigo, 2048×46 bits útiles; 1 de la RAM interna, lectura de
dato anterior), 11 bloques DSP. Sigue siendo la tarjeta aislada.

Límites: es la tarjeta aislada; en el núcleo anfitrión cambian la colocación,
el reloj real y las entradas, que aquí no tienen restricción (patillas
virtuales). La comprobación en el anfitrión de 80 MHz queda pendiente. Las
restricciones se justifican por el RTL (arriba), no por una comprobación
automática del netlist: una consulta de abanico de salida desde la fase de
habilitación en el Timing Analyzer no siguió las habilitaciones de los
bloques M10K, DSP ni de parte del FM, y no se usa como prueba.
