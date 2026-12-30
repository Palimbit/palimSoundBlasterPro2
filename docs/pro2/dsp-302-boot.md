# DSP 3.02 sobre el puente de la tarjeta 2.0: primera simulación

18 de noviembre de 2026. Simulación con Verilator del firmware 3.02 real en el
JT8051 con `rtl/mcu/sb_mcu.sv` y `rtl/mcu/sb_mcu_bridge.sv` **sin modificar**.
No es una prueba en placa ni contra una tarjeta real.

## Cambio

`tests/sb_mcu_tb.sv` y `tools/test_mcu.py` aceptan la versión mayor
(`MAJOR`, `--major`, 2 por defecto). El RTL no cambia.

## Resultado

```text
python tools/prepare_mcu.py --output build/mcu-deps
python tools/test_mcu.py --output build/mcu-302-r1 --firmware work/firmware-local/ct1341_v302.hex --major 3 --minor 2
PASS MCU firmware=3.2 clock=50000000 checks=78
```

La prueba es la misma que se usa con el 2.02: reset y AAh, versión (E1h),
E0h, E4h/E8h, D1h, DAC directo (10h), constante de tiempo y bloque de DMA
(40h, 14h) con su IRQ, IRQ forzada (F2h), dos bloques en auto-init
(48h, 1Ch), cadencia de 12 MHz y reset.

Controles negativos con el mismo firmware, ambos rechazados:

| Control | Fallo esperado y obtenido |
|---|---|
| `irq` (el acuse de IRQ se mueve al puerto de datos) | `IRQ read acknowledgement` |
| `movx-live` (MOVX lee el dato sin registrar) | `response got e8 expected 5a` |

## Identificación

- JT8051: commit `f64dbe2fd4a93df954d74248bf65b4abe8d97a57`; las doce fuentes
  coinciden con `config/jt8051-dependency.json`.
- Microcódigo generado con Go 1.23.4: `jt8051.uc` y `jt8051.vh` coinciden con
  los hashes fijados. `jt8051_param.vh` no coincide: su cabecera lleva la
  fecha de generación. Tres generaciones del mismo día dieron el mismo fichero.
- Firmware: imagen de 4.096 bytes, CRC32 `4701c5fc`, convertida a Intel HEX en
  `work/` (fuera de Git).

## Lo que no cubre

- Los comandos propios del 3.xx: alta velocidad (9xh) y A0h/A8h.
- La grabación: el 3.02 lee el ADC por P1 con P2.4 y este puente todavía
  ofrece el comparador de la 2.0 en P2.5.
- P2.2 y P2.3, que el puente no usa.
- No se volvió a ejecutar con el firmware 2.02: no está en esta copia de
  trabajo. El valor por defecto de `MAJOR` conserva su comprobación.
