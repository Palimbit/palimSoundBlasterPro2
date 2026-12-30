# FM de la Pro 2: OPL3

19 de noviembre de 2026. Síntesis FM con el núcleo OPL3 de Greg Taylor y un
adaptador de puertos propio. Simulación y síntesis; **no hay comparación con un
YMF262 real ni con otra implementación**.

**9 de diciembre de 2026:** este bloque ya no forma parte de la tarjeta Pro 2.
La tarjeta usa de momento un OPL2 (JTOPL2) como desviación temporal
([FM OPL2](opl2.md), issue #10). El adaptador, su prueba y su síntesis
aisladas se conservan para la vuelta al OPL3.

## Dependencia

| | |
|---|---|
| Origen | [gtaylormb/opl3_fpga](https://github.com/gtaylormb/opl3_fpga), commit `491a4dc9bb25c33e0183caaf683102b9ce273bc1` (21 de septiembre de 2025) |
| Autor | Greg Taylor; las cabeceras acreditan además a Robson Cozendey (OPL3 en Java) y Steffen Ohrendorf (OPL3 en C++) |
| Licencia | LGPL-3.0-or-later, con aviso en cada fichero |
| Ficheros usados | 21: el paquete, memorias, operadores y canales |
| No se usa | el módulo superior, la interfaz de host con su FIFO, los temporizadores, el divisor de reloj, I2S y el software |

Es el mismo esquema que el OPL2 (`docs/opl.md`): los ficheros no se guardan en
Git. `tools/prepare_opl3.py` los toma del commit fijado de un clon local en
`reference/opl3_fpga`, los normaliza a LF, aplica
[el parche de adaptación](../../patches/opl3_fpga/0001-palimbit-opl3-adaptations.patch)
y deja el resultado en `build/opl3-deps`. Cada entrada y cada salida se
comprueba contra [el manifiesto](../../config/opl3-dependency.json).

El parche (LGPL-3.0-or-later) cambia cinco ficheros y repite las adaptaciones
ya aplicadas al OPL2:

- `opl3_pkg`: reloj de 28,125 MHz, salida de 16 bits y divisor fijo 566.
- `channels`, `envelope_generator`, `operator`, `phase_generator`: las
  memorias de estado se borran en el reset o al desactivar la tarjeta.
- `envelope_generator`: valor por defecto para `requested_rate_p0`.

No se ha portado el cambio del OPL2 que condiciona la forma de onda al bit WSE
del registro 01h: es propio del YM3812.

## Adaptador

`rtl/opl/sb_pro_opl3.sv` (GPL-3.0-or-later), derivado del adaptador AdLib de
la tarjeta 2.0:

| | |
|---|---|
| Puertos | 388h..38Bh y base+0..base+3 a las cuatro direcciones del chip; base+8 y base+9 a las direcciones 0 y 1 |
| Lectura | la dirección 0 devuelve el estado; las demás, FFh, como la interfaz de host del original |
| Estado | bits 7..5 de los temporizadores, bits 4..0 a 0. Así distingue el software este chip de un YM3812, que da 06h |
| Temporizadores | `pcs86_adlib_timers`, el mismo módulo de la tarjeta 2.0, solo para el banco 0 |
| Frecuencia de muestreo | 3.579.545/72 Hz exactos de media, sin reloj generado |
| Salida | `pcm_left` y `pcm_right`, 16 bits con signo |
| Reset | escribe cero en los dos bancos de registros |

## Resultado

```text
python tools/prepare_opl3.py
python tools/test_pro_opl3.py --output build/pro-opl3-r2 --negative-controls
PASS PRO OPL3 clock=50000000 checks=37
REJECTED opl2-status: status at rest is 00h
REJECTED one-bank: left only
REJECTED bank1-timers: bank 1 register 04h does not start a timer
REJECTED status-everywhere: address 1 reads FFh
```

Comprueba: mapa de puertos; estado 00h en reposo; la detección AdLib por
temporizador en 388h y en base+8/9; que el registro 04h del banco 1 no arranca
un temporizador; silencio sin nota; una nota encaminada a la izquierda, a la
derecha, a los dos lados y a ninguno en modo OPL3; emparejado de cuatro
operadores; que fuera del modo OPL3 las rutas se ignoran; la frecuencia de
muestreo; y silencio y arranque limpio al desactivar y reactivar.

La prueba mide actividad y rutas. **No valida el timbre, las envolventes ni la
afinación**: eso exigiría comparar con un chip real.

## Síntesis

Quartus Prime 21.1.0 Lite, solo Analysis & Synthesis, adaptador más núcleo
(`synth/pro_opl3_area.tcl`).

| Destino | Lógica | Registros | Memoria | Multiplicadores |
|---|---|---|---|---|
| Cyclone V (5CSEBA6U23I7) | 984 ALM estimados, 1.518 ALUT | 863 | 7.792 bits en bloques | 1 bloque DSP |
| Cyclone IV E (EP4CE55F23C8) | 6.556 elementos lógicos | 3.230 | 7.759 bits | 2 de 9 bits |

En Cyclone IV E el coste es mucho mayor: buena parte de las memorias pequeñas
con lectura asíncrona acaba en registros.

## Lo que falta

- Volver a montar un OPL3 en la tarjeta y llevar sus dos canales a la salida
  de audio (issue #10).
- La detección por 388h que describe Creative devuelve 06h con OPL2 y 00h con
  OPL3; aquí el reposo da 00h. No se ha probado con un programa de detección
  real.
- Validar la síntesis contra una referencia.
