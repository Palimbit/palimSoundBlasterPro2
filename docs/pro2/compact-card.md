# Tarjeta Pro 2 pequeña

22 de diciembre de 2026. `rtl/card/sb_pro2_compact_card.sv` es la misma
tarjeta que [`sb_pro2_card`](card.md) con otro microcontrolador y sin lo que
no cabe en una FPGA pequeña. Simulación con el firmware 3.02 real y síntesis
dentro de una máquina (PCS 286 en SiDi, Cyclone IV E). **No hay prueba en
placa ni comparación con una tarjeta real.**

## Qué cambia respecto a `sb_pro2_card`

| Bloque | `sb_pro2_card` | `sb_pro2_compact_card` |
|---|---|---|
| Microcontrolador | JT8051 en `sb_card_mcu` | `palim_mcs51` (palimPCPeripherals), ciclo de máquina de 1 MHz como habilitación del reloj |
| Programa del DSP | `sb_firmware_store`: dos bancos, CRC | una memoria de 4.096 bytes que escribe el anfitrión (`program_*`); el microcontrolador queda en reset hasta `program_valid`; sin CRC |
| Puente, mezclador, reparto estéreo | `sb_card_bridge`, `sb_pro_mixer`, `sb_pro_stereo` | los mismos ficheros, sin cambios |
| FM | `sb_pro_opl2` | el mismo, con `COMPACT` de JTOPL2 (parámetro nuevo, 0 por defecto) |
| Niveles y salida | `sb_pro2_audio`: suma, satura y remuestrea a 48 kHz | `sb_pro2_levels`: voz y FM por separado, cada una con su nivel y el general, sin sumar; la suma es de quien la usa |
| Puerto de juegos, entrada de CD | sí | no |

El cableado de los puertos del 8051 es el de [patillas](dsp-302-pins.md) y
[cableado](dsp-302-ports.md): una patilla de P1 o P2 es el cerrojo del puerto
Y lo que la tarjeta pone; P1 lee el convertidor mientras P2.4 está a 0; el
buzón recibe un pulso cuando sube RD o WR de un MOVX y el byte leído se
mantiene para el microcontrolador. La RAM interna de `palim_mcs51` no se
borra en el reset (`sb_mcu_iram` sí lo hace en la otra tarjeta); el programa
3.02 la inicializa antes de usarla.

Las lecturas mínimas y los puntos sin documentar son los mismos que en la
tarjeta grande, porque los bloques son los mismos: [registros](ct1345-registers.md),
[reparto](stereo-switch.md), [FM](opl2.md), curva de nivel y relación entre
voz y FM en [tarjeta](card.md).

Con el microcontrolador en reset por falta de programa, el mezclador y el FM
siguen respondiendo y la voz queda en silencio.

## Prueba

```text
python tools/test_pro2_compact.py --output <carpeta> --firmware <imagen de 4.096 bytes> \
    --peripherals <palimPCPeripherals> --reference <JT8051 con su microcódigo generado> \
    --jtopl <modules/jtopl/hdl con COMPACT> [--mutants [--part I/N] [--references <carpeta de una pasada completa>]]
```

`tests/sb_pro2_compact_tb.sv` pone las dos tarjetas lado a lado con el mismo
guion de accesos al bus, DMA e interrupciones, cada una a su ritmo, y escribe
lo que hace cada una. La herramienta compara los dos registros (bytes
leídos, mapa de puertos, códigos del DAC, interruptor de altavoz, bytes de
DMA en los dos sentidos, interrupciones, niveles de salida) y además
comprueba los valores documentados en esta carpeta. Guiones: detección
(reset, versión E1h, mapa de puertos, identificación E0h, eco E4h/E8h,
interrupción F2h y su acuse en 22Eh), mezclador (lectura y escritura de
todos los índices), DAC directo y niveles, DMA de un ciclo, auto-inicializado,
alta velocidad, estéreo, FM por 388h y por los puertos de la tarjeta,
grabación, y la tarjeta sin programa.

La imagen del firmware es entrada de la prueba y no está en el repositorio.

Resultado del 22 de diciembre de 2026, firmware 3.02: diez guiones, 1.412
sucesos iguales en las dos tarjetas y conformes con lo documentado. De 62
cambios del RTL nuevo (`--mutants`), 57 rechazados. Los cinco que pasan no se
ven en los puertos de la tarjeta con este programa:

- `runs with no program`: sin `program_valid` la memoria de programa sigue
  direccionada por el anfitrión, así que el microcontrolador no ejecuta el
  programa aunque salga del reset.
- `P1 pins without the latch` y `P1 always the converter`: el programa 3.02
  pone P1 a FFh antes de leer el convertidor y solo lee P1 con P2.4 a 0.
- `switch misses mixer reset`: tras un reset del mezclador el modo es mono, y
  volver a estéreo exige escribir 0Eh, que también reinicia el reparto.
- `cycle runs in reset`: solo cambia la fase del ciclo de máquina al salir
  del reset.

## Diferencias entre los dos microcontroladores

Con el mismo programa las dos tarjetas dan los mismos bytes y los mismos
sucesos. El tiempo no es igual:

- **Periodo de muestra con constante de tiempo.** Con D3h (45 µs) la tarjeta
  pequeña alterna 44 y 46 µs, 45 µs de media; la de JT8051 da 46 µs
  constantes. Con la orden de alta velocidad las dos dan 22 µs. La constante
  de tiempo de Creative es 256 − 1.000.000/frecuencia, así que el valor
  documentado es el de la tarjeta pequeña.
- La respuesta al reset del DSP llega unas decenas de ciclos de reloj antes
  o después según el microcontrolador.

## Pendiente

- Prueba en placa y comparación con una tarjeta real.
- Lo pendiente de la tarjeta grande: OPL3 (issue #10), filtros y entradas
  (issue #18), CD-ROM (issue #19), lecturas mínimas (issues #12 a #17).
