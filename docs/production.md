# Composición para empezar con MiSTer

[Inicio](../README.md) · [Estado](project-status.md) · [Firmware](firmware.md)

`sb_card_production` es la composición de periférico para integración:
**un JT8051, memoria cargable de firmware y una sola ruta de audio**.
No instancia `sb_card`, `sb_dsp`, `sb_profiles` ni el sumador de desarrollo
`sb_card_audio`. El prototipo por comandos continúa disponible por separado.
La composición y su banco son GPL-3.0-or-later; los filtros, memoria y
puentes propios conservan MIT. JT8051 se consume sin modificar, en la revisión
identificada en [licencias](licensing.md); no se incluye su checkout ni firmware.

## Parámetros y archivos

La configuración inicial de MiSTer es `CLOCK_HZ=50000000`, `COMPACT_PCM=1`, `ECONOMY=1`,
`GRID_HZ=384000`, `PCM_HZ=48000`, `BANKS=2`, `INTEL_RAM=1`,
`DEVICE_FAMILY="Cyclone V"`. El genérico conserva `COMPACT_PCM=0` por defecto;
el adaptador MiSTer lo selecciona a uno. Con `COMPACT_PCM=0`, `ECONOMY=0`
elabora la referencia detallada y `ECONOMY=1` la económica equivalente.
Con `COMPACT_PCM=1` se elabora la [salida PCM compacta](compact-pcm.md),
con los filtros y FIR conservados y una nueva etapa final digital.
La selección es constante al compilar, independiente del destino; el camino
descartado no ocupa recursos. La composición completa está cualificada a
**50 MHz**. Los ensayos anteriores de filtros aislados a 28,125 MHz no
acreditan esta composición: una prueba de captura a esa frecuencia produjo
`output_network.overrun` en la referencia detallada. No se publica como pasada.
El reloj de CPU del XT puede ser otro; el adaptador resuelve su cruce de dominio.

El listado reproducible de fuentes está en
[`synth/production_area.tcl`](../synth/production_area.tcl):

- `sb_card_production`, `sb_card_mcu`, `sb_card_bridge`, `sb_gameport`.
- `sb_firmware_store`, `sb_mcu_iram`.
- Los seis archivos HDL del JT8051 fijado y sus cabeceras/microcódigo generados
  por `tools/prepare_mcu.py`. `jt8051.uc` es microcódigo abierto del núcleo,
  distinto del firmware DSP; debe estar accesible en el directorio de compilación.
- `sb_audio_chain`, `sb_audio_economy`, `sb_audio_output`,
  `sb_audio_output_serial`, `sb_audio_mac_pipeline`, `sb_audio_pipelined_sources`,
  `sb_audio_fine_sources`, `sb_audio_fast_aperture`,
  `sb_audio_frame_sum`, `sb_audio_decimator`, `sb_audio_decimator_serial`,
  `sb_audio_normalize` y sus cinco tablas `*.svh`, con `rtl/analog` en la
  búsqueda de includes. Analizar ambos caminos no significa instanciar ambos.
- `sb_audio_pcm` y `sb_pcm_output` para la nueva opción compacta. El
  [listado de consumo como submódulo](submodule.md) exporta sólo las fuentes
  del perfil elegido, con dependencias abiertas verificadas por hash.

Los motores OPL2 y CMS quedan fuera. Se conecta **un único OPL2** ya existente
y, si se habilita CMS, un único par SAA1099 externo a esta composición.
El anfitrión debe resetear esos motores con el reset global y aplicar sus
activaciones; los strobes de escritura de la tarjeta ya están condicionados
por la configuración activa. Este top representa el periférico; la
[integración experimental MiSTer](mister-integration.md) conecta el XT en una
variante separada y conserva su build estable.

## Contrato del anfitrión

Todas las señales pertenecen a un `clk` síncrono. `io_read`, `io_write` y
`dma_ack` representan **una transacción por pulso**, no niveles ISA mantenidos.
El adaptador XT debe resolver AEN, DACK, direcciones altas, espera del OPL y
cruces de dominio antes del periférico. No conectar directamente strobes ISA
asíncronos. Los puentes ISA y de espera existentes son referencias separadas;
los wrappers de desarrollo que instancian `sb_card` no son el top de producción.
`io_base` se mantiene fijo durante la ejecución; cualquier cambio de base
se prepara con reset global y sin transacciones pendientes.

| Interfaz | Responsabilidad |
|---|---|
| `reset_n` | Inicialización del cargador; invalida los bancos. |
| `cold_reset` | Reset de máquina: detiene MCU/audio, permite cargar y aplica opciones; conserva las imágenes válidas. |
| `requested_card`, `requested_bank` | Selección pendiente, aplicada durante `cold_reset`. El reset del puerto DSP no la aplica ni borra IRAM. |
| `cms_enabled`, `gameport_enabled` | Opciones instaladas capturadas también al reset global. |
| `load_*`, `bank_valid`, `busy`, `load_error` | Protocolo de [4/8 KiB y CRC32](firmware-store.md). Sin imagen válida, MCU parado; los bytes llegan desde un archivo externo. |
| `io_*`, `dma_*`, `irq` | E/S, DMA de entrada/salida e interrupción sin 8237/PIC duplicados. El core decide el IRQ libre; IRQ5 no se presume disponible. |
| `opl_*`, `cms_write`, `cms_a0`, `sound_wdata` | Accesos a motores externos. OPL en 388h/389h; alias base+8/9 sólo con Snark. CMS en base+0..3. |
| `opl_volts` | Entrada mono Q28 en voltios equivalentes, antes del prefiltro OPL de tarjeta. |
| `cms_left_volts`, `cms_right_volts` | Suma por canal de ambos chips, Q28: 1500 Ω × corriente inyectada; sumidero negativo. Véase [la escala CMS](cms-prefilter.md). No conectar PCM16 crudo. |
| `adc_sample`, `midi_*`, `axis_*`, `buttons_n` | Entrada digital de captura, UART y controles. El comparador no incluye previo/AGC físico calibrado. |
| `audio_*` | PCM16 firmado, pulso válido a 48/96 kHz, frame y etiqueta temporal. El backend conserva cada muestra hasta la siguiente. |

`None` libera todos los puertos y peticiones, silencia la tarjeta y no produce
muestras válidas. `AdLib` sólo presenta OPL; `Snark Barker` habilita MCU y
funciones instaladas. El [contrato de menú](../config/production-menu.json)
es distinto del menú de perfiles de desarrollo: aquí no hay opción HDL experimental.

El **PC Speaker queda en el core** y sigue disponible con `None`, `AdLib`
y `Snark Barker`. Su ganancia y la de tarjeta se ajustan en vivo e
independientemente en el mezclador anfitrión, después de la respuesta de
tarjeta. `volume_setting` representa las cuatro posiciones del potenciómetro
modelado; no sustituye esos dos controles de volumen. No duplicar filtros,
normalización ni conversión de tasa para la misma función en el backend.
Ese contrato del potenciómetro corresponde al modelo de red analógica.
En PCM compacto `volume_setting=0/1/2/3` es silencio/cuarto/mitad/máximo
digital, aplicado antes de saturar. El adaptador MiSTer sincroniza y convierte
el ajuste OSD y no vuelve a atenuar el PCM en el mezclador.

## Audio económico sin reducir precisión

La ruta nueva comparte el cálculo entre términos/canales:

- Red de volumen/acoplamiento: dos multiplicadores de 40×40, frente a cuatro.
- FIR estéreo: un multiplicador de 32×32, frente a dos.
- Se conservan filtros de fuentes, apertura a 1,536 MHz, coeficientes,
  anchos Q28/Q30/Q36, redondeo, saturación y memoria de condensadores.

No es el sumador simple antiguo ni una reducción de bits. Los acumuladores
de 84/72 bits admiten la suma completa sin desbordamiento interno antes del
redondeo; cambiar el orden de las sumas no cambia su resultado. Las muestras
se comparan por frame y etiqueta, con **cero LSB de diferencia** en la batería.
La prueba incluye pasos, impulsos, PRBS rápida, canales distintos, cambios de
mute/volumen, sobrecarga, recuperación y reinicio. Se comprueba la escala
normal de 4 V y una escala de prueba de 1 V para ejercitar el recorte PCM.
La igualdad con la referencia no añade calibración física que ésta no tuviera.

La [segmentación para cerrar tiempos](audio-timing.md) conserva estos anchos
y separa operandos, multiplicación, acumulación y redondeo. El DSP procesa
dos términos por ciclo para mantener su calendario de eventos. La referencia
anterior permanece sin modificar. Las tres fuentes publican exactamente sus
muestras y etiquetas tres ciclos después; el potenciómetro conserva esa asociación.

La batería actual mide **402 ciclos / 8,04 µs** extra frente a la referencia para
384 kHz → 48 kHz a 50 MHz; antes eran 393. El contrato de procesamiento admite
`48*(GRID_HZ/PCM_HZ )+18` a `+42` ciclos, incluida una entrada pendiente de la
red de salida. No cambia la cadencia representada ni el retardo de grupo FIR
de 24 muestras de salida. El backend debe aceptar esa latencia.

## Reproducir y consultar evidencia

Estimaciones históricas **anteriores a la segmentación**, a 50 MHz, rejilla
de 384 kHz y PCM de 48 kHz. Sus hashes están en el recibo de producción;
no describen el área de la revisión segmentada actual. El fitting de máquina
completa se recoge en [la continuación temporal](mister-timing-validation.json):

| Composición | Cyclone V: ALM estimadas / DSP | EP4CE55: LE / multiplicadores de 9 bits | RAM lógica |
|---|---:|---:|---:|
| Audio detallado | 4.556 / 35 | 14.320 / 116 | 4 KiB |
| Audio económico | 4.303 / 24 | 13.500 / 74 | 4 KiB |
| Tarjeta con audio detallado | 7.183 / 36 | 21.648 / 117 | 12 KiB |
| Tarjeta con audio económico | **6.982 / 25** | **20.806 / 75** | 12 KiB |

La tarjeta incluye dos bancos de firmware cargable, sin bytes inicializados.
La reducción de DSP del audio en Cyclone V es del 31,4%; el ahorro de lógica
es más modesto. No confundir ALM estimadas, LE y bloques DSP entre familias.
La prueba compara **11.078 frames estéreo** entre las cinco configuraciones,
incluyendo sus reinicios, con cero diferencia de muestra y latencia comprobada.

Con las dependencias y ROM locales obtenidas según la [guía](usage.md):

```powershell
python -X utf8 tools/qualify_audio_economy.py --output build/audio-economy-local --negative-controls
python -X utf8 tools/qualify_production.py --output build/production-local --negative-controls
python -X utf8 tools/qualify_production.py --output build/production-intel-local --intel-ram
python -X utf8 tools/simulate.py --output build/hdl-production-local --negative-controls
python -X utf8 tools/synthesize_production.py --output build/production-area-local
```

Para repetir el modelo Intel de Cyclone IV, añadir
`--device-family "Cyclone IV E"` al ensayo `--intel-ram` usando otra salida.
`tools/package_production.py` consolida seis carpetas de evidencia (`--audio`,
`--card`, `--intel-cv`, `--intel-civ`, `--area`, `--basic`) y verifica que sus
hashes todavía correspondan a las fuentes actuales antes de escribir el JSON.

Los directorios de salida deben ser nuevos. Las pruebas privadas comprueban
identidad de ambas ROM, carga de 4/8 KiB, arranque, versión/eco, DAC, DMA en
ambos sentidos, IRQ, retención IRAM en reset DSP, menú frío, OPL/CMS y ausencia
en los 65.536 puertos con `None`. Las mutaciones deben ser rechazadas.
La rama Intel se contrasta con el modelo local del fabricante, sin copiarlo.

Los resultados consolidados, hashes de fuentes y recursos se publican en
[`production-validation.json`](production-validation.json). Las cifras son de
Analysis & Synthesis, sin fitting, cierre temporal ni prueba física. Incluyen
la tarjeta y el audio seleccionados, pero excluyen XT, OPL2, motores CMS y
backend. EP4CE55 necesita su presupuesto completo: este ahorro inicial no
demuestra que quepa con el XT. Siguen pendientes adaptador SD/OSD, escalas de
los motores del anfitrión, integración experimental y pruebas DOS/placa.
