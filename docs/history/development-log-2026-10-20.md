# Registro histórico de desarrollo

Este documento conserva la portada acumulativa anterior al saneamiento del
repositorio del 20 de octubre de 2026. Sus cifras y límites pertenecen a hitos
distintos; las afirmaciones iniciales de licencia, firmware o integración no
describen por sí solas el estado actual. Consultar el README raíz y
`../project-status.md` para el estado vigente. No es una guía de instalación.

---

# Snark Barker FPGA — primera etapa verificable

**Destino confirmado: PC XT en SiDi, MiST y MiSTer.**
Placa e implementación de audio se elegirán independientemente al compilar;
MiSTer también podrá seleccionar la ruta detallada. El contrato está definido
en `config/fidelity-scope.json`; el cableado de la composición final está pendiente.
`docs/xt-target-boundary.md` fija la separación tarjeta/XT/backend y recoge la
revisión de duplicaciones. La composición final debe conservar un único MCU
con ROM seleccionable, una instancia OPL2 y una ruta equivalente de audio.
El prototipo por comandos permanece separado. Los mapas anteriores no
acreditan fitting en SiDi original ni MiST; la prioridad es medir y compactar
la composición sin recortar funciones o fidelidad.

**Prioridad para un PC FPGA:** `docs/fpga-fidelity-scope.md` distingue los
modelos de investigación de los bloques necesarios en ejecución. El previo
y AGC físicos no bloquean la captura digital por la interfaz existente ni el
cierre de compatibilidad de DMA/MIDI/gameport. El previo RTL sigue aislado;
la entrada analógica original conserva sus limitaciones documentadas.

**Contraste del AGC:** `docs/agc-spice.md` compara las ecuaciones propias con
un simulador de circuitos independiente y una variante de modelos Diotec.
Analiza la sensibilidad a C38 y conserva las limitaciones de parámetros,
amplificador y calibración física. El AGC aún no tiene RTL.

**Entrada de micrófono:** `docs/mic-input.md` añade un previo lineal aislado
con filtro, ganancia y polarización nominales del esquema. Se prueba en ambos
relojes y se sintetiza por separado. El AGC tiene una referencia numérica con
parámetros pendientes de contraste; aún no tiene RTL ni integración con MCU.

**ADC variable y DMA:** `docs/adc-dynamic.md` amplía la captura con ambas ROM
y relojes, ocho decisiones SAR por byte, todos los códigos, cambios durante
conversión, presión DMA, auto-init y reset con dato pendiente. La referencia
reconstruye las decisiones y verifica el transporte. Conserva el RTL existente;
la integración del previo, AGC y contraste físico siguen pendientes.

**Transitorios y márgenes:** `docs/audio-transients.md` prueba pasos DAC,
mute/desmute, cambios de volumen durante cálculos y sobrecarga sintética en la
cadena completa. Comprueba retención de C1, saturación de una salida de ensayo
y vuelta al rango, con referencia continua estéreo. El RTL y su área se mantienen;
los márgenes observados son finitos y la calibración física sigue pendiente.

**Respuesta global de audio:** `docs/audio-response.md` añade 36 barridos
nominales, tonos en el RTL completo con ambos relojes y una onda rápida
comparada con una referencia continua antes de PCM16. El RTL y su área no
cambian. Se distinguen error numérico, aproximación temporal y calibración
física pendiente; el ensayo nuevo usa entradas eléctricas sintéticas.

**Cadena local hasta PCM:** `docs/audio-chain.md` compone las tres ramas a
1,536 MHz, volumen/acoplamiento cargado, FIR y salida PCM16 a 48/96 kHz.
Conserva los bloques anteriores y usa ambas ROM sólo en simulación local.
La síntesis mide ahora la composición propia de audio; quedan fuera los motores
MCU/OPL/CMS, ISA y la máquina. Sigue pendiente el contraste físico y fitting.

**DAC DSP con firmware real en simulación:** `docs/native-dsp-audio.md` conecta
P1/P2.0 de JT8051 a una rama ideal que respeta cada cambio de código y mute.
La suma con OPL/CMS usa ambas ROM locales, sin distribuirlas. El backend común
se compone ahora en `audio-chain.md`; sigue pendiente la calibración física.

**OPL2 y alineación de audio:** `docs/opl-alignment.md` documenta una nueva rama
OPL2 a 1,536 MHz, alineada con CMS, y una suma que comprueba el índice de cada
muestra. La primera batería usa DSP sintético; `native-dsp-audio.md` añade
el DAC MCU real en simulación y `audio-chain.md` la salida PCM común.

**CMS con fuentes complejas:** `docs/cms-complex.md` amplía la rama rápida
con dos chips, doce voces programadas, cuatro modos de ruido, cambios de
registro y mute/reanudación sin borrar la respuesta RC. Es cobertura nueva
del RTL existente; conserva su área y los límites de calibración física.

**Alternativa CMS rápida:** `rtl/analog/sb_cms_prefilter.sv` mantiene la rama
RC de CMS a 1,536 MHz y reduce tasa después del filtrado. `docs/cms-prefilter.md`
documenta las pruebas nativas/sintéticas, el alias residual y el coste aislado.
Ruido y varias voces se amplían en `cms-complex.md`; la cadena está en `audio-chain.md`.

**Estado y siguiente paso:** `docs/project-status.md` consolida lo implementado
y lo pendiente. `docs/cms-alias.md` comprueba con el núcleo CMS sin modificar que
promediar antes de aplicar la red de mezcla introduce alias por encima del
criterio elegido; el camino de alta fidelidad debe resolver ese orden antes
de integrar la cadena. No cambia el RTL de los bloques medidos.

**Adaptación temporal de fuentes:** `rtl/analog/sb_audio_aperture.sv` promedia
niveles retenidos a resolución del reloj para no perder pulsos entre ventanas
de 192/384 kHz. `docs/audio-aperture.md` registra las pruebas exactas, el coste
y la atenuación añadida. Sigue pendiente el control completo del alias CMS
antes de adoptar esta opción en la cadena de alta fidelidad.

**Antialias y reducción de tasa:** `rtl/analog/sb_audio_decimator.sv` prepara
salida de 48/96 kHz desde 192/384 kHz, manteniendo Q28. El FIR y la RAM circular
se verifican por separado; véase `docs/audio-decimator.md`. No convierte aún
las tasas nativas de OPL2/CMS ni integra la cadena completa.

**Salida PCM con escala explícita:** `rtl/analog/sb_audio_normalize.sv`
convierte tensiones Q28 a PCM16 con redondeo y protección de rango, sin
multiplicadores. `docs/audio-normalize.md` separa esa referencia de salida de
la calibración absoluta OPL2/CMS, que sigue pendiente de contraste físico.
El bloque permanece aislado; no filtra, remuestrea ni integra la tarjeta.

**Mezclador equivalente:** `rtl/analog/sb_mixer_equiv.sv` modela por separado
la mezcla estéreo y las cargas/filtros previos de OPL2 y CMS con un multiplicador
compartido. Sus entradas usan unidades físicas definidas; la escala desde los
PCM de los chips sigue pendiente. Véase `docs/mixer-equiv.md`. No sustituye
el mezclador digital anterior ni añade una simulación de potencia.

**Alcance en FPGA:** `docs/fpga-fidelity-scope.md` distingue las funciones y la
respuesta sonora que deben conservarse de la entrega física de potencia. Los
modelos analógicos detallados siguen como referencia; se priorizan mezcla,
filtros y salida digital portátil. El TEA2025B tiene una caracterización
nominal separada, sin nuevo RTL ni afirmación de validación física.

**Volumen y entrada de potencia:** `rtl/analog/sb_dac_volume.sv` añade un
potenciómetro cargado y C1 hasta la entrada incremental del TEA2025B, en una
alternativa aislada. Los cuatro ajustes son fracciones resistivas, pendientes
de calibrar con el giro del mando. `docs/dac-volume.md` documenta supuestos,
pruebas y límites; todavía no modela el amplificador de potencia ni se integra.

**Mute y acoplamiento:** `rtl/analog/sb_dac_switched.sv` añade un clamp ideal,
estados de los condensadores y una terminación de prueba explícita. Comparte
el multiplicador y conserva las cargas entre mute y desmute. El alcance,
las unidades y las limitaciones están en `docs/dac-switched.md`.

**Filtro del DAC ejecutable:** `rtl/analog/sb_dac_linear.sv` simula por separado
la escala nominal del DAC, el filtro y su rama de mezcla, con salidas en voltios.
`docs/dac-linear.md` distingue error numérico, aproximación analógica y las
etapas todavía necesarias para conectarlo a la tarjeta.

**Envolventes CMS comprobadas:** `docs/envelopes.md` identifica y corrige en
una variante separada el ataque único del SAA1099. El original permanece
intacto. `docs/analog-stages.md` añade las primeras ecuaciones del filtro del
DAC y las ganancias de mezcla, pendientes de completar y contrastar físicamente.


**OPL2 conectado:** `rtl/opl/sb_card_opl_system.sv` conecta el OPL2 existente
mediante una pasarela con espera ISA, manteniendo todas las dependencias de
OlivettiPCS86 en modo de solo lectura. `docs/opl.md` distingue las pruebas de FM
real, la regresión de periféricos y síntesis de las comprobaciones físicas
pendientes. Las composiciones anteriores se conservan.


**Tarjeta digital ampliada:** `rtl/card/sb_card_isa.sv` añade DMA en ambos
sentidos, ADC por comparador ideal y firmware, MIDI, gameport, dos CMS SAA1099
opcionales y mezcla saturada. OPL2 conserva su interfaz externa. Las nuevas
composiciones están separadas del prototipo anterior; `docs/card.md` detalla
pruebas, licencias, síntesis y las partes todavía pendientes para reproducir
la tarjeta física. Las descripciones de primera etapa de abajo son históricas.

**Límites DMA y velocidades:** `docs/limits.md` recoge 104 casos con ambos
firmwares/relojes, bloques PCM de hasta 65.536 bytes, DMA tardío y la colisión
entre nueva IRQ y reconocimiento. Resultados y hashes en
`docs/limits-validation.json`; el RTL de producción sigue sin cambios.

**Causa ADPCM localizada:** `docs/adpcm-cause.md` contrasta los casos con un
segundo 8051 independiente y aísla la diferencia Creative/Anchor en el contador
del firmware. JT8051 y el RTL de producción permanecen sin cambios. La
evidencia está en `docs/independent-validation.json`.

**Bloques y high-speed:** `docs/streams.md` documenta pruebas de continuación,
encadenamiento, auto-init ADPCM, modo rápido y DMA tardío. Hay diferencias de
muestras entre recorridos y entre Creative/Anchor; se conservan como hallazgos
pendientes de contraste físico en `docs/streams-validation.json`.

**Validación ADPCM:** `docs/fidelity.md` describe la nueva batería de muestras
y trazas Creative/Anchor, con comparación independiente de software y controles
negativos. `docs/fidelity-validation.json` conserva los resultados, diferencias
y hashes; no constituye validación contra hardware físico.

**Selección preparada para menú:** `rtl/sb_profiles.sv` permite Creative 2.02,
Anchor 2.01, HDL experimental o tarjeta desactivada, aplicados al reiniciar el
sistema. La especificación está en `config/dsp-menu.json` y el contrato y las
pruebas comparativas en `docs/profiles.md`. El menú de OlivettiPCS86 aún no se ha
modificado ni se le han reservado bits OSD. Las cifras de etapas anteriores
que aparecen más abajo corresponden a aquellas revisiones; consultar
`docs/profiles-validation.json` para el selector combinado actual.

**Continuación centrada en fidelidad:** ya existe una alternativa MCU con
JT8051 y ROM externa en `rtl/mcu/`. Arranca firmware Anchor 2.01 y Creative
2.02 en simulación. Su alcance, licencias y reproducción se describen en
`docs/mcu-alternative.md`; el prototipo por comandos de esta primera etapa
se conserva para comparación. La alternativa MCU no está cubierta globalmente
por MIT: se aplican sus avisos GPL-3.0-or-later por archivo.

Proyecto independiente para desarrollar un periférico Sound Blaster mono de
8 bits e integrarlo más adelante en OlivettiPCS86. **Es un subconjunto experimental
de comandos DSP, no una Sound Blaster completa, una SB Pro 2.0 ni un puerto HDL
de Snark Barker.** La tarjeta original es la referencia eléctrica y documental.

La copia original está intacta en `reference/snark-barker`, commit
`56ed836bd18a120ae084216a1a2f9f8f1fc77076`. No se ejecuta ni se incorpora su
firmware. El código nuevo es MIT; la licencia no se extiende a la referencia.

## Resultado de esta etapa

- HDL propio sintetizable: reset DSP con respuesta AA, consulta de versión
  1.05, identificación E0, DAC directo, constante de tiempo, DMA mono 8 bits
  single-cycle, pausa/continuación, mute y silencio temporizado.
- Longitud DMA de 1 a 65.536 bytes, IRQ retenida hasta leer base+0E y diagnóstico
  de DMA tardío. Base de E/S configurable; IRQ y DMA son señales lógicas para
  que el sistema seleccione canal y ruta.
- Adaptador opcional de bus de bytes con respuesta registrada y paso de puertos
  no seleccionados, incluido el OPL2 existente.
- Simulación aprobada con CLOCK_HZ de 50 MHz, 28,125 MHz y 12 MHz; 196.734
  comprobaciones por ensayo DSP, prueba de bus y dos controles negativos.
- Síntesis aislada Quartus 21.1: estimación de 259 ALMs en Cyclone V y 424 LEs
  en Cyclone IV E; 117 registros, cero bits de memoria y cero DSP/multiplicadores.
  No hay ajuste, Fmax, cierre temporal, pruebas DOS, audio físico ni FPGA cargada.

## Organización

| Ruta | Contenido |
|---|---|
| `reference/snark-barker/` | Clon original ignorado por el repositorio propio |
| `rtl/sb_dsp.sv` | Periférico con puertos DSP, motor PCM y DMA |
| `rtl/sb_byte_bus.sv` | Adaptador opcional para bus normalizado de bytes |
| `tests/` | Bancos originales autocontenidos, sin ROM/DOS externo |
| `tools/simulate.py` | Reproducción de simulaciones y controles negativos |
| `tools/audit_reference.py` | Inventario por archivo y comprobación estructural HEX |
| `synth/area.tcl` | Síntesis aislada, sin pines de placa ni bitstream |
| `docs/` | Investigación, contrato, resultados y continuación |
| `build/`, `work/` | Productos y herramientas locales ignorados |
| `outputs/` | Informe y paquete de entrega sin material de terceros |

## Reproducir

Con Python 3, Verilator 5.x y un compilador C++ instalado:

```powershell
python tools/simulate.py --output build/mi-ensayo --negative-controls
python tools/audit_reference.py
```

El directorio de salida de cada ensayo debe ser nuevo. El paquete de entrega no
incluye el clon, herramientas ni firmware; para reconstruir la referencia:

```powershell
git clone https://github.com/schlae/snark-barker.git reference/snark-barker
git -C reference/snark-barker checkout 56ed836bd18a120ae084216a1a2f9f8f1fc77076
```

El entorno de esta sesión utiliza Verilator 5.050 de MSYS2 en
`work/toolchain/ucrt64/`, con MSYS2 UCRT64 en `C:/msys64`. También pueden pasarse
`--verilator` y `--verilator-root`. El runner confina los temporales a build/ y
limita el compilador a dos procesos. Véase `docs/toolchain.md` para procedencia,
huellas y reproducción de la herramienta portable.

Para repetir ambas síntesis con un manifiesto de fuentes verificable:

```powershell
python tools/synthesize.py --output build/otra-sintesis
```

También se puede usar Quartus directamente: crear un directorio nuevo bajo
build/, situarse en él y ejecutar:

```powershell
& C:/intelFPGA_lite/21.1/quartus/bin64/quartus_sh.exe -t ../../synth/area.tcl cv
# Elegir civ para EP4CE55F23C8; cv selecciona 5CSEBA6U23I7.
```

La síntesis incluye el adaptador y parámetros de E/S dinámicos; el área final
de un sistema con constantes y OPL2 será diferente. No usa los 128 MB de SDRAM:
el DMA debe leer la memoria del sistema a través de su controlador externo.

Consultar `docs/interface.md` antes de integrar y `docs/research.md` para las
fuentes, la decisión DSP/8051 y los límites de compatibilidad. La primera etapa
no permite anunciar compatibilidad completa con DSP 1.05 pese a responder esa
versión para explorar software antiguo.
