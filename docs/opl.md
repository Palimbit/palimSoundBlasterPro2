# OPL2 conectado a la tarjeta, con espera ISA

18 de octubre de 2026. Esta continuación añade archivos en `rtl/opl/` y
conserva los módulos anteriores. `sb_card_opl_system` es una composición local
de prueba y síntesis: conecta la tarjeta al OPL2 existente, incluyendo su
adaptador de registros, temporizadores y salida PCM. No integra la tarjeta
en una máquina de OlivettiPCS86, no programa placas y no contiene firmware.

## Origen del OPL2 y preparación

El sintetizador es [gtaylormb/opl2_fpga](https://github.com/gtaylormb/opl2_fpga),
commit `e1abf4b83052be781d74b2e3e4c76bc641d7328e`, de Greg Taylor. Sus cabeceras
reconocen además el código OPL3 de Robson Cozendey (Java) y Steffen Ohrendorf
(C++). Los archivos son LGPL-3.0-or-later y **no se versionan aquí**.

`tools/prepare_opl.py` toma los 21 archivos usados del commit fijado de un clon
local en `reference/opl2_fpga`, los normaliza a LF y aplica
[el parche de adaptación](../patches/opl2_fpga/0001-palimbit-opl2-adaptations.patch)
(LGPL-3.0-or-later). El resultado queda en `build/opl-deps/opl2`. Cada archivo
de entrada y de salida se comprueba contra
[el manifiesto](../config/opl2-dependency.json). **No es el upstream sin adaptar.**
El parche cambia siete archivos:

- Reloj de 28,125 MHz, salida de 16 bits y divisor fijo 566 en `opl2_pkg`.
- `generate`/`endgenerate` explícitos en `mem_single_bank` para Quartus 21.1.
- Memorias de estado borradas en reset/desactivación (`channels`,
  `envelope_generator`, `operator`, `phase_generator`).
- Valor por defecto de `requested_rate_p0`, sin latch inferido.
- Selección de forma de onda condicionada al bit WSE del registro 01h.

El adaptador de bus `cpu_pcs86_adlib_byte` y los temporizadores
`pcs86_adlib_timers` son de Palimbit, GPL-3.0-or-later. Están en `rtl/opl/adlib/`,
importados sin cambios del commit `79f77377df80c7f696925c84900b86d018a3c4f9`
de OlivettiPCS86 (antes fpgaMach), donde se escribieron junto con las
adaptaciones. `tools/opl_context.py` verifica la preparación y ambos adaptadores
y entrega sus rutas a compiladores y síntesis. Las composiciones nuevas son
GPL-3.0-or-later; el puente de protocolo y el adaptador ISA nuevos son MIT.
El módulo `sb_card_opl_isa` permite usar otro endpoint con el mismo contrato
de petición/respuesta.

### Continuidad con la evidencia anterior

Hasta noviembre de 2026, la preparación se leía de un checkout de OlivettiPCS86
(etiqueta `<pcs86>` en los resúmenes JSON). La preparación reconstruida desde el
upstream público es **idéntica byte a byte**: los 21 `staged_sha256` y los dos
adaptadores coinciden, y el hash de la evidencia de origen sigue registrado
como `pinned_evidence_sha256`. Los metadatos nuevos sólo difieren en las rutas
y en `mode`. Por eso los empaquetadores que comparan el contexto con un resumen
anterior requieren volver a cualificar antes de empaquetar.

Preparación local, una vez:

```text
git clone https://github.com/gtaylormb/opl2_fpga.git reference/opl2_fpga
python tools/prepare_opl.py
```

## Protocolo y relojes

`sb_isa_wait_adapter` emite una sola operación por intervalo IOR/IOW y
añade `iochrdy`. El host debe mantener dirección, dato y tipo de ciclo hasta
que IOCHRDY sea alto en un flanco de muestreo. Un intervalo inactivo muestreado
separa ciclos. No incluye transceptores, tolerancia a 5 V ni CDC.

`sb_opl_request_bridge` captura el acceso y conserva `req_valid`, dirección,
escritura y dato hasta `req_ready`. Después espera `rsp_valid`, sin repetir la
petición. Los dos pares 388h/389h y base+8/base+9 se remapean a 388h/389h para
la interfaz existente. Las lecturas del puerto impar siguen devolviendo FF
sin acceder al backend. Un error del backend completa con FF y activa
`opl_error`, que se conserva hasta el siguiente acceso OPL o reset.

Durante una lectura pendiente, la tarjeta no conduce datos válidos. Cuando
llega la respuesta, libera IOCHRDY, entrega el byte y lo retiene hasta terminar
el ciclo. Los accesos DSP, CMS y gameport no esperan al OPL; las transferencias
DMA reconocidas por DACK conservan su sentido y no se convierten en accesos FM.

Si un host abandona un ciclo antes de aceptación, se cancela la petición.
Si la aceptación ya ocurrió, no se puede deshacer la operación del backend:
se consume su respuesta sin entregarla al siguiente acceso. Los nuevos accesos
OPL esperan hasta terminar ese drenaje; otros puertos siguen disponibles.
Ambos extremos deben compartir reset y el backend debe emitir exactamente una
respuesta por petición aceptada. No hay timeout automático para un backend
que nunca responda: se requiere reset para recuperar ese caso.

Todo funciona con el reloj común a 50 o 28,125 MHz. El OPL2 existente genera
una cadencia media de `3.579.545 / 72` = 49.715,9028 muestras/s. Se retrasa
un flanco el enable del mezclador para consumir el nuevo PCM retenido, sin
usar la muestra anterior por la coincidencia de registros. Los intervalos
de salida se comprueban como 1005/1006 ciclos a 50 MHz y 565/566 a 28,125 MHz.

El primer acceso espera las 256 escrituras de limpieza que ya realiza el
bloque existente. El reset DSP por puerto conserva el estado FM; el reset
global borra sus registros y estado. La selección de firmware continúa
aplicándose sólo con reset global. El volumen OPL reutiliza los cuatro
estados del bloque existente: completo, mitad, cuarto y mute. Esto todavía
no modela el potenciómetro ni las ganancias analógicas de Snark Barker.

## Pruebas y límites de lo demostrado

`sb_opl_bus_tb` usa un endpoint controlado para variar la aceptación y la
latencia de respuesta, incluida respuesta en el mismo ciclo de aceptación.
Comprueba metadatos y aliases, ciclos prolongados, errores, cancelación antes
y después de aceptar, drenaje, reset, AEN, dirección completa y DMA.

`sb_opl_audio_tb` instancia el OPL2 **real existente**, los dos CMS y el MCU.
Se ejecuta con Creative 2.02 y Anchor 2.01 a ambos relojes. Comprueba:

- Espera de arranque, estado inicial, aliases y lecturas del puerto impar.
- Expiración de ambos temporizadores por tiempo transcurrido; leer estado
  repetidamente no fabrica desbordamientos.
- Un tono sostenido propio de aproximadamente 440 Hz, programado por ISA.
- 4096 muestras firmadas por ejecución, paso hasta ambos canales del mezclador
  y cadencia racional. El análisis espectral debe localizar el tono a 440 ±2 Hz.
- Mute, retención de la voz tras reset DSP y silencio tras reset global.
- Ausencia de errores del endpoint, fuga hacia otros dispositivos y overrun.

La batería de periféricos repite los 256 códigos ADC, 273 bytes de captura
normal/autoinit/rápida, reproducción DMA y MIDI TX/RX/interrupción con ambos
firmwares a 50 MHz, usando ya la nueva composición y adaptador ISA. Las pruebas
anteriores a ambos relojes siguen registradas para sus fuentes originales.
El prototipo por comandos vuelve a pasar `tools/simulate.py` con negativos.

Tres controles negativos nuevos alteran exclusivamente archivos locales:
alias remapeado incorrectamente, IOCHRDY siempre alto y salida PCM forzada a
cero. No se muta ninguna dependencia externa.

Esta evidencia demuestra la conexión digital y pruebas funcionales de FM;
no demuestra equivalencia con un YM3812 físico. Quedan por contrastar voces,
envolventes, ritmo y particularidades del sintetizador contra hardware, además
de la respuesta analógica de la tarjeta y los otros pendientes de `card.md`.
Los CMS están instanciados en la composición, pero el tono medido en esta
batería se realiza con sus salidas silenciadas. No se atribuye una prueba de
música simultánea de todos los motores a ese caso.

## Reproducción y síntesis

```text
python tools/qualify_opl.py --output build/opl-NEW --creative work/firmware-compare/sbv202.hex --negative-controls
python tools/simulate.py --output build/hdl-opl-NEW --negative-controls
python tools/synthesize_opl.py --output build/opl-area-NEW
```

`--stage` permite indicar otra preparación en `build/`; se verifica contra el
mismo manifiesto.
Si no existe una preparación compatible, el runner se detiene y no crea una
copia ni altera el contexto. Los HEX se proporcionan localmente como en las
etapas previas, sin incluirlos en ningún paquete.

`opl-validation.json` y `opl-evidence/` registran fuentes, hashes, dependencias,
trazas, espectros, negativos y síntesis. El top de síntesis
`sb_card_opl_system` incluye DSP, selector, IRAM por registros, ISA con espera,
gameport, dos CMS, OPL2 existente y mezcla. Excluye la ROM del DSP, la máquina
CPU/8237/PIC, sección analógica y conexiones físicas. Sólo se ejecuta Analysis
& Synthesis en Cyclone V y Cyclone IV: no fitting, Fmax, bitstream ni placa.

La primera estimación combinada en Cyclone IV produjo tres advertencias
276027, en `operator_out_mem`, `phase_acc_mem` y `feedback_mem` del OPL2.
Aquella estimación no se acepta como implementación validada. La configuración
local `synth/opl_area.tcl` fuerza exclusivamente esos tres bancos a lógica
mediante `RAMSTYLE_ATTRIBUTE logic`; los archivos externos siguen intactos.
La [documentación de Intel sobre inferencia de memoria](https://www.intel.com/content/www/us/en/docs/programmable/683082/25-1/controlling-ram-inference-and-implementation.html)
describe esta opción. El verificador exige que el informe confirme los tres
bancos en lógica y que no aparezca 276027; no oculta el aviso mediante
`no_rw_check`. La estimación final incorpora el coste de esos registros.
Esta política forma parte de la configuración medida y debe conservarse al
reutilizar el top; una inferencia de RAM diferente requiere su propia validación.

La siguiente prioridad es calificar las envolventes CMS, caracterizar la
sección analógica y ampliar los casos de captura/MIDI y gameport. La integración
con una máquina y la validación física permanecen como fases distintas.
