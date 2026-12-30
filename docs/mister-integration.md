# MiSTer: integración experimental con PCS86

[Inicio](../README.md) · [Producción](production.md) · [Obtener firmware](firmware.md)

La variante conecta `sb_card_production` al core PCS86: cargador HPS/OSD,
E/S del procesador, DMA1, IRQ3, un OPL2 compartido y mezcla estéreo con
volúmenes independientes de tarjeta y PC Speaker. Las fuentes del core original
y su build estable permanecen en lectura. La variante se genera en `build/`,
sin cambiar su rama ni programar la placa.

El [recibo de entrega privada del 25 de octubre](mister-delivery-20261025.md)
documenta la copia verificada del RBF y los archivos de prueba a la SD del
propietario. El arranque y la validación física siguen pendientes.

## Base identificada

- Checkout consultado: OlivettiPCS86 (core MiSTer), rama `feature/ep55-sdram-video`,
  HEAD `a2d63f8764cbe7abd58287506c8c32894022ec4c` al preparar la integración.
- La entrada efectiva es el snapshot **`mister-video-fifo-20261022-r1`**, no
  una mezcla con los cambios posteriores de EP55. Se registran sus 407 archivos
  de entrada por hash en el manifiesto de la variante.
- RBF estable preservado: SHA-256
  `f3efb0777c9b74b2ac7d502eba0bac1f2168f2826583fbe7c8f1937490df25f4`.
- CPU y PLL sin modificaciones: configuración de 10 MHz y soporte 8080
  conservados por sus fuentes originales. Pin CPU del recibo de la base:
  `a71175a3e75ca33aa2df847c606066979be06e04`.
- Se reutiliza el OPL2 ya adaptado por el core, upstream
  `gtaylormb/opl2_fpga`, commit `e1abf4b83052be781d74b2e3e4c76bc641d7328e`.
  Sus 21 fuentes coinciden con el recibo AdLib del core; las fuentes y sus
  avisos LGPL se leen en su ubicación existente, sin copiarlas al repositorio.

El contexto anterior `79f77377...`, usado por ensayos aislados, sigue siendo
una referencia histórica separada. La integración nueva no cambia ese pin.
La composición de integración es GPL-3.0-or-later; los nuevos puentes propios
son MIT. Los demás componentes conservan sus licencias y procedencias.

## Relojes y propiedad de los bloques

```mermaid
flowchart LR
    HPS["SD / OSD de MiSTer"] --> LOAD["Carga con espera y CRC"]
    XT["Bus PCS86 / DMA1"] --> CDC["Puente de transacciones"]
    LOAD --> ROM["RAM de firmware: dos bancos"]
    CDC --> MCU["Un JT8051"]
    ROM --> MCU
    CDC --> OPL["Un OPL2 existente"]
    MCU --> AUDIO["Respuesta de tarjeta / PCM48"]
    OPL --> AUDIO
    CMS["Un par CMS opcional"] --> AUDIO
    AUDIO --> CARDGAIN["Volumen de tarjeta"]
    SPK["PC Speaker y su filtro"] --> SPKGAIN["Volumen de altavoz"]
    CARDGAIN --> MIX["Mezcla estéreo / backend MiSTer"]
    SPKGAIN --> MIX
```

El servicio del core, HPS y mezclador permanecen a 28,125 MHz. La tarjeta,
JT8051, OPL y CMS trabajan en el reloj existente de 50 MHz de la placa.
Los puentes de petición/respuesta retienen cada paquete hasta su confirmación,
con dos etapas de sincronización. Un puente adicional transporta pares PCM
completos; no se sincronizan por separado los bits de una muestra.

La tarjeta entrega PCM al mezclador y backend existentes de MiSTer. Su reloj
de 50 MHz es independiente del reloj HDMI que reconfigura HPS. El control
del enlace HDMI y el cambio de modo de vídeo pertenecen a la plataforma;
su revisión general se mantiene fuera del alcance de este periférico.

El OPL es una sola instancia, utilizada tanto por AdLib en 388h/389h como
por los alias 228h/229h de Snark Barker. Su adaptador conserva timers y
cadencia racional de muestreo. La ruta económica conserva los filtros y la
precisión documentados en [producción](production.md).

La selección `None` presenta respuestas de dispositivo ausente en las ventanas
reservadas del adaptador anfitrión, sin activar la tarjeta. El resto del bus
continúa hacia los periféricos y memoria originales. No se duplica el 8237,
el PIC, la CPU, la RAM de la máquina ni el filtro del PC Speaker.

## Menú y carga de firmware

| Campo | Bits de estado | Aplicación |
|---|---|---|
| Card: None / AdLib / Snark Barker | 12:11 | Reset global |
| DSP: Creative 2.02 / Anchor 2.01 | 13 | Reset global |
| Card volume: 100 / 50 / 25 / Mute | 15:14 | En vivo |
| PC Speaker volume: 100 / 50 / 25 / Mute | 9:8, originales | En vivo e independiente |
| CMS instalado | 16 | Reset global |
| Gameport instalado | 17 | Reset global |

Los dos selectores de archivos usan `F1` y `F2`, protocolo `ioctl` con
`WIDE=0`, dirección por byte y `ioctl_wait`. El HPS gestiona el sistema de
archivos de la SD. Se usa el número de archivo de los seis bits bajos del
índice, conforme a las interfaces oficiales de
[CONF_STR](https://mister-devel.github.io/MkDocs_MiSTer/developer/conf_str/) y
[hps_io](https://mister-devel.github.io/MkDocs_MiSTer/developer/hps_io/).

El archivo requerido es **BIN binario de 4.096 bytes**, no el Intel HEX textual.
Prepararlo localmente desde las imágenes identificadas:

```powershell
python -X utf8 tools/prepare_mister_firmware.py --output build/mister-private-firmware-local
```

El preparador verifica SHA-256 y genera `creative202.bin`, `anchor201.bin`
y un recibo privado con sus hashes y CRC. Los BIN permanecen excluidos de Git.
La [guía de firmware](firmware.md) conserva repositorios, commits y ensamblado
local de Creative; el preparador no concede derechos de redistribución.

1. Tener el BIN local en la SD y elegir su selector correspondiente: Creative
   en `Load Creative DSP`, Anchor en `Load Anchor DSP`.
2. La transferencia mantiene el PC en reset global. Cada byte cruza al dominio
   de tarjeta con confirmación; se comprueban direcciones, longitud y CRC.
3. Al confirmar la imagen se libera el reset. Cargar un banco conserva el otro.
   Una transferencia incorrecta invalida su banco y señala error.
4. Elegir `Card=Snark Barker` y el perfil correcto, y aplicar `Reset PCS 86`
   si esas opciones se cambiaron después de cargar. Un reset del puerto DSP
   conserva el perfil y la IRAM, sin sustituir este reset de máquina.

El arranque sin firmware válido mantiene detenido el MCU, sin detener el PC.
`None` y `AdLib` no necesitan firmware DSP. Los bancos sobreviven a los resets
de máquina; la reconfiguración/inicialización de la FPGA los invalida.

Base SB: **220h, IRQ3, DMA1**. IRQ5 sigue reservado al disco y IRQ7 al paralelo.
Para programas DOS, seleccionar esos valores; una variable de entorno básica
es `SET BLASTER=A220 I3 D1`. No se afirma compatibilidad de todos los drivers.

## Preparación y compilación aisladas

```powershell
python -X utf8 tools/stage_mister.py --core <checkout-de-OlivettiPCS86> --output build/mister-snark-local
python -X utf8 tools/qualify_mister.py --stage build/mister-snark-local --output build/mister-tests-local --negative-controls
python -X utf8 tools/qualify_mister_dma.py --stage build/mister-snark-local --native-evidence build/mister-tests-local --output build/mister-dma-local
python -X utf8 tools/build_mister.py --stage build/mister-snark-local
```

Se necesita la base local identificada y sus dependencias. El preparador
comprueba su RBF, genera un proyecto `PCS86Snark` separado y sólo transforma
el top, la conexión de periféricos y los listados locales. Mantiene todos los
archivos de CPU, caché, vídeo y relojes. MiSTer genera además su macro de fecha
`build_id.v`; ese cambio no se presenta como una modificación de CPU.

`--audio reference` en `stage_mister.py` prepara una variante privada que
selecciona `COMPACT_PCM=0, ECONOMY=0` en la misma composición. `--audio equivalent`
selecciona la red analógica económica. La opción por defecto es `compact`,
que selecciona [PCM compacto](compact-pcm.md) con volumen previo a saturación
y sincronizado. Se elabora un solo camino. El fitting de un camino no acredita
el de la otra variante. Ambas rutas pasan la batería nativa de integración
con ambas ROM. Sólo la económica tiene fitting del conjunto; sus controles
negativos comprueban CRC y separación de volúmenes.

Los datos de fitting de esta página corresponden al hito original de la red
analógica. La evidencia posterior de PCM compacto del donante y la validación
del código importado se distinguen en [la guía del submódulo](submodule.md).

Tras una corrección exclusiva de restricciones, `build_mister.py --resume-fit`
puede reutilizar el mapeo cuya identidad de fuentes se sigue comprobando.
No utilizarlo para eludir la síntesis de un RTL modificado.

El resultado experimental queda dentro de `build/`. Su BIOS del PC es la
entrada privada preexistente de la base; **el RBF no es una entrega pública**.
El firmware DSP se carga después y no se incorpora al bitstream. No se copian
ROM, fuentes de terceros ni bitstreams al contenido versionado de este proyecto.

## Fitting y temporización del conjunto

Quartus Lite 21.1 completa fitting, ensamblado y temporización de rutas
restringidas para `5CSEBA6U23I7`:

| Recurso | Uso | Capacidad |
|---|---:|---:|
| ALM | 33.452 | 41.910 |
| Bloques RAM | 496 | 553 |
| DSP | 85 | 112 |

| Comprobación | Peor margen |
|---|---:|
| Setup | +0.059 ns |
| Hold | +0.241 ns |
| Recovery | +4.006 ns |
| Removal | +0.695 ns |
| Minimum Pulse Width | +0.370 ns |

El dominio de sonido de 50 MHz alcanza **+2,975 ns de setup**. El margen
global más estrecho, **+0,059 ns**, pertenece a HDMI; pasa el análisis pero
debe conservarse visible al validar la placa y al modificar el core.

Las matrices y el FIR están segmentados sin cambiar coeficientes, precisión,
muestras ni etiquetas. Los diez registros de liberación de reset están
identificados; los registros internos habilitados del MCU conservan un contrato
temporal acotado. [Detalle y pruebas](audio-timing.md).

Quedan 4 entradas y 50 salidas de plataforma sin restricción completa y la prueba
física de placa. El RBF conserva la BIOS privada de su base y permanece local.
No se han programado placas ni heredado los ensayos físicos del build de vídeo.
La [auditoría de E/S](mister-io-audit.md) identifica cada extremo y confirma
que la misma lista ya existía en la base. El
[protocolo de placa](mister-board-validation.md) concreta las pruebas pendientes.

## Evidencia y límites

El recibo actual [mister-timing-validation.json](mister-timing-validation.json)
separa pruebas funcionales, fitting, temporización y placa. El recibo del primer
fitting, que no cumplía la temporización, no se distribuye. El actual incluye hashes de
las fuentes, de los informes y del RBF estable preservado.

- 1.200 respuestas entre relojes, cancelación por reset y 511 sumas CMS
  comparadas con la escala racional exacta.
- Ambas ROM a través de `ioctl`: arranque, versión, eco, selección fría,
  DMA en ambos sentidos, IRQ, timers/alias OPL y audio FM.
- Archivos con CRC incorrecto, longitud corta/larga y dirección alta que
  no puede truncarse sobre la imagen. El otro banco conserva su validez.
- PC Speaker independiente con tarjeta silenciada y con `None`; audio de
  tarjeta presente con altavoz silenciado. Mutaciones de CRC y volumen ligado
  deben ser rechazadas.
- 8237 real del core con ambos firmwares: 32 bytes de reproducción y 32 de
  captura, contenido en memoria, final de bloque y reconocimiento de IRQ.
- Regresión del prototipo original con sus controles negativos, como exige
  el contrato del repositorio; ese prototipo no se instancia en la integración.

Las simulaciones nuevas no ejecutan la CPU x86 completa ni programas DOS.
La prueba real de carga desde SD, audio físico, juegos y estabilidad de disco
tras reset sigue siendo de placa. Los resultados físicos de la base de vídeo
no se heredan como una validación de esta variante.

La captura recibe por ahora una fuente digital constante `80h`; no hay entrada
física de micrófono conectada. Gameport conserva el modelo de ejes desconectados
y botones liberados; MIDI no tiene transporte externo en este primer adaptador.
CMS conserva los límites de la dependencia identificada y sus
[notas de envolventes](envelopes.md). Las escalas nominales de audio no son una
calibración de la tarjeta física. EP4CE55/DeMiSTify permanece como trabajo posterior.
