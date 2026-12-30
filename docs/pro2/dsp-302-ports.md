# DSP 3.02: cableado de la Pro 2 en el microcontrolador aislado

18 de noviembre de 2026. Simulación con Verilator del firmware 3.02 real. No
es una prueba en placa ni contra una tarjeta real.

## Cambio

`rtl/mcu/sb_mcu.sv` gana el parámetro `PRO2` (0 por defecto, que deja el
cableado de la Sound Blaster 2.0 como estaba). Con `PRO2=1`:

| Señal | Origen | Comportamiento |
|---|---|---|
| `adc_data` (entrada) | conversor externo | se lee por P1 mientras P2.4 está a 0 |
| `adc_read_n` (salida) | P2.4 | pulso a 0 por cada muestra leída |
| `record_stereo` (salida) | P2.3 | selección de grabación estéreo |
| `aux_p22` (salida) | P2.2 | función desconocida; se expone sin interpretar |
| P2.5 | — | sin comparador: se lee a 1 |

`rtl/mcu/sb_mcu_bridge.sv` no cambia. La lectura de un puerto en el JT8051
devuelve el cerrojo Y las patillas, como un puerto cuasi bidireccional; el
firmware escribe FFh en P1 antes de leer una muestra.

## Resultado

```text
python tools/test_mcu.py --output build/mcu-302-ports-r1 --firmware work/firmware-local/ct1341_v302.hex --major 3 --minor 2
PASS MCU firmware=3.2 clock=50000000 checks=176
```

A las comprobaciones comunes con el 2.02 se añade, solo con `MAJOR=3`:

- Arranque frío: P2.3 y P2.2 a 0.
- 20h: devuelve el valor de `adc_data` con un único pulso de P2.4 por muestra.
- A8h sube P2.3 y baja P2.2; A0h baja P2.3 y deja P2.2; ACh sube las dos; 60h
  con el DMA parado no cambia nada.
- 91h: un bloque de tres bytes en alta velocidad, IRQ al terminar, y el DSP
  vuelve a aceptar comandos.
- 90h: dos bloques en alta velocidad con auto-init; un reset en ese modo
  conserva el estado (altavoz encendido) y el siguiente reset arranca en frío.
- Sin desbordamiento de buzón en toda la sección.

Control: el mismo firmware con `MAJOR=2` (cableado 2.0) compila y se rechaza
en la comprobación de versión (`response got 03 expected 02`).

## Tarjeta: microcontrolador y puente dúplex

19 de noviembre de 2026. `rtl/card/sb_card_mcu.sv` recibe el mismo parámetro
`PRO2` y las mismas tres salidas; la muestra se toma de su entrada
`adc_sample`. `rtl/card/sb_card_bridge.sv` no cambia: ya transfería por DMA en
los dos sentidos. `rtl/card/sb_card.sv` y `rtl/card/sb_card_production.sv`
siguen instanciándolo con el cableado 2.0.

```text
python tools/test_card_mcu_pro2.py --output build/card-pro2-r1 --firmware work/firmware-local/ct1341_v302.hex
PASS CARD MCU PRO2 firmware=3.2 clock=50000000 checks=104
```

La prueba nueva (`tests/sb_card_mcu_pro2_tb.sv`) cubre, con un conversor que
presenta un valor distinto tras cada lectura:

- versión, arranque frío y conversión directa (20h);
- reproducción por DMA (14h) a través del puente dúplex;
- grabación por DMA de un bloque (24h): cuatro muestras en orden, una lectura
  del conversor por muestra, IRQ al final;
- grabación con auto-init (2Ch), dos bloques, y fin con DAh tras el bloque en
  curso, sin más peticiones después;
- grabación en alta velocidad (99h) y vuelta a aceptar comandos;
- A8h y A0h sobre P2.3.

Control negativo `wiring20` (mismo firmware, cableado 2.0): rechazado en
`direct sample returns the converter value`.

## Síntesis

Quartus Prime 21.1.0 Lite, solo Analysis & Synthesis, `sb_mcu` aislado con ROM
de programa externa (`tools/synthesize_mcu.py`, opción nueva `--pro2`). Sin
ajuste, sin restricciones de tiempo y sin placa.

| Destino | `PRO2=0` | `PRO2=1` |
|---|---|---|
| Cyclone V (5CSEBA6U23I7), ALM estimados | 2.518 | 2.565 |
| Cyclone V, ALUT combinacionales | 3.526 | 3.463 |
| Cyclone IV E (EP4CE55F23C8), elementos lógicos | 6.003 | 5.978 |
| Cyclone IV E, funciones combinacionales | 4.872 | 4.840 |
| Registros (ambos destinos) | 1.441 | 1.441 |

El cableado Pro 2 no cuesta lógica apreciable. No se sintetizó
`sb_card_mcu` ni la tarjeta completa.

## Lo que no cubre

- Grabación en alta velocidad con auto-init (98h) y grabación estéreo real:
  P2.3 se expone, pero nada alterna todavía los canales de entrada.
- La tarjeta completa: `sb_card` y `sb_card_production` no activan `PRO2`.
- Grupos 6, B y C con el DMA en marcha.
- Ajuste y temporización: solo hay síntesis.
- No se repitió la prueba con el firmware 2.02 (no está en esta copia).
