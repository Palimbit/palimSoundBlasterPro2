# Estado histórico antes de preparar Git

Copia de conservación. El estado vigente está en `../project-status.md`.

# Estado consolidado y trabajo pendiente

20 de octubre de 2026. Proyecto independiente Snark Barker FPGA. Esta lista
consolida hitos posteriores a las listas históricas de `card.md`, `streams.md`
y `opl.md`. «Probado» significa el alcance de las simulaciones identificadas;
no equivale a validación de silicio o de una placa.

## Lo que ya existe

| Área | Estado y evidencia |
|---|---|
| DSP y bus | Camino experimental por comandos y alternativa MCU JT8051 separados; mailboxes, ISA síncrono, DMA, IRQ y espera OPL probados. `profiles.md`, `card.md`, `opl.md`. |
| Firmware alternativo | Creative 2.02 y Anchor se comparan localmente. Selector capturado en reset global; el reset DSP conserva perfil e IRAM. No es aún un menú OSD de máquina. `profiles.md`. |
| OPL2 | Núcleo externo consumido sólo en lectura, con FM, estado/timers y cadencia racional. Nueva rama equivalente rápida, mute con cola RC y publicación alineada con CMS. `opl.md`, `opl-alignment.md`. |
| CMS | Dos chips, tonos/ruido y aislamiento estéreo probados. Las envolventes tienen una alternativa de corrección aislada; la fase de arranque sigue pendiente. `envelopes.md`. |
| ADC y MIDI | Comparador/firmware y UART reales en la simulación; 256 códigos ADC estáticos, capturas DMA y modos MIDI concretos probados. No están implementados en el perfil HDL experimental. `card.md`, `opl.md`. |
| ADC variable | Ambos firmwares y relojes, decisiones SAR reconstruidas, 256 códigos directos y por DMA, señales variables, auto-init, presión de DMA y reset con dato pendiente. Amplía validación del comparador ideal. `adc-dynamic.md`. |
| Previo de micrófono | Filtro y amplificador lineales con T2 abierto, aislados, verificados y sintetizados para ambos relojes. Referencia no lineal del AGC con parámetros sin calibrar; AGC RTL e integración con comparador pendientes. `mic-input.md`. |
| Contraste AGC | Red nodal independiente en ngspice, variante con modelos de fabricante, refinamiento y sensibilidad a C38. Contrasta las ecuaciones propias, sin calibrar el transistor original; AGC RTL pendiente. `agc-spice.md`. |
| ADPCM | Comparaciones y discrepancias registradas; un segundo modelo 8051 ayudó a aislar causas en firmware. No es certificación física de muestras/tiempos. `adpcm-cause.md`. |
| Audio equivalente | Bloques separados de DAC/filtro, mute, acoplamiento, volumen y mezcla con referencias numéricas y estimaciones de área. `dac-switched.md`, `dac-volume.md`, `mixer-equiv.md`. |
| Exportación de audio | Normalizador PCM y FIR de 192/384 a 48/96 kHz verificados aisladamente; contrato de RAM comprobado por separado. `audio-normalize.md`, `audio-decimator.md`. |
| Cadena compuesta | Tres ramas rápidas, suma, volumen/acoplamiento común, FIR y PCM16 en composición local con firmware, OPL y CMS nativos. Cuatro fracciones resistivas y salidas 48/96 kHz; síntesis conjunta del audio propio, sin motores ni máquina. `audio-chain.md`. |
| Respuesta global | Barrido nominal de 20 Hz a 18 kHz, tonos sintéticos por las tres ramas en RTL y onda rápida frente a seis estados continuos y el mismo FIR. Mediciones antes de PCM16, ambos relojes y salidas; área anterior conservada. `audio-response.md`. |
| Transitorios y márgenes | Pasos DAC, mute, mezcla y volumen capturado durante trabajos activos, con referencia continua de 17 estados. Sobrecarga sintética, clipping de salida estrecha y retorno al rango. Rangos observados y refinamiento flotante documentados, sin nuevo RTL. `audio-transients.md`. |
| Adaptación temporal | El promedio→mezcla lento falla el criterio de alias. La rama CMS a 1,536 MHz pasa los casos de tono/sintéticos y ahora amplía cobertura a dos chips, ruido, doce voces programadas y cambios de registro. Sigue sin certificar silicio o calibración física. `audio-aperture.md`, `cms-alias.md`, `cms-prefilter.md`, `cms-complex.md`. |
| Alineación y suma | Primera batería con DSP sintético, seguida de P1/P2.0 de JT8051 con ambas ROM: 131.072 muestras sumadas y 1.024 bytes DMA comprobados. El DAC/filtro/mute sigue siendo ideal; OPL/CMS y sus índices continúan durante reset DSP. `opl-alignment.md`, `native-dsp-audio.md`. |

## Prioridad dentro de esta etapa local

Destino confirmado: **tarjeta SB para PC XT en SiDi original, MiST y MiSTer**.
La revisión `xt-target-boundary.md` precede a las prioridades históricas de
abajo. Primero excluir de la composición final el prototipo por comandos
duplicado con el MCU, definir un único propietario para OPL/gameport y medir
una ruta de audio equivalente económica. Conservar todas las funciones y su
fidelidad; simplificar la implementación y compartir infraestructura del XT.
El anfitrión XT no se ha inspeccionado ni integrado. Los mapas actuales
Cyclone IV usan EP4CE55, no prueban fitting en SiDi EP4CE22 o MiST Cyclone III.

Actualización de alcance del 20 de octubre: **priorizar compatibilidad visible
por el PC y una implementación digital equivalente eficiente**. Los modelos
SPICE de micrófono y AGC son referencias externas a síntesis. El previo RTL
es un experimento aislado; no se ha convertido en una dependencia de la
tarjeta. La captura digital ya tiene interfaz y pruebas con ambos firmwares.
Cerrar DMA máximo, cobertura MIDI/gameport y arranque CMS tiene precedencia
sobre profundizar en transistores o macromodelos. Las prioridades analógicas
detalladas de la lista siguiente se entienden dentro de su configuración
opcional de fidelidad, sin bloquear el avance funcional. Véase
`fpga-fidelity-scope.md`.

1. **Resolver la conversión nativa con fidelidad.** Tratar las transiciones
   CMS y su red analógica antes de la reducción de tasa. La nueva rama rápida
   pasa los casos documentados, incluidos ruido, varias voces/chips y cambios
   de registro en la ampliación `cms-complex.md`. OPL2 ya tiene su rama rápida
   alineada con CMS (`opl-alignment.md`). La nueva rama DSP sigue cada evento
   de P1/P2.0 con firmware real en simulación, incluidos mute y reset de puerto
   (`native-dsp-audio.md`). Las tres ramas ya incorporan sus polos y ganancias
   de mezcla, que no deben duplicarse. La cadena nueva aplica la red común
   antes de reducir tasa (`audio-chain.md`). Falta el contraste físico,
   incluida la dinámica real del transistor de mute.
2. **Ampliar la caracterización global de audio.** La composición hasta PCM
   ya se prueba con ambos firmwares, relojes, rejillas y salidas. El hito
   `audio-response.md` añade 36 barridos nominales, 24 tonos en RTL y cuatro
   comparaciones de onda rápida con la red continua, usando entradas eléctricas
   sintéticas. `audio-transients.md` añade ocho escenarios de pasos y sobrecarga,
   retención de C1 y márgenes finitos, con controles de volumen durante cálculos.
   Quedan más cobertura de señales nativas, combinaciones de peor caso,
   asentamiento prolongado y calibración y política de plataforma. Los
   puntos nominales no son un barrido físico ni exhaustivo del RTL. La síntesis propia
   no incluye motores MCU/OPL/CMS, firmware, ISA ni la máquina; no es el área
   total de tarjeta o fitting.
3. **Contrastar niveles y controles.** Calibración absoluta/relativa OPL2/CMS,
   volumen frente a giro real, respuesta según carga y transitorios. Las tensiones
   nominales y los errores numéricos actuales no sustituyen capturas físicas.
4. **Cerrar casos de periféricos y compatibilidad.** La captura con señal variable,
   límites de código, bloques de uno/257 bytes y auto-init amplía su cobertura
   en `adc-dynamic.md`, incluyendo presión DMA y reset. Quedan la entrada de
   micrófono: contrastar AGC, implementar su equivalente e integrar el previo
   con el comparador MCU; también bloques máximos y contraste físico, MIDI polling/timestamps/
   desbordamientos, gameport resistencia→tiempo
   y redisparo, arranque de envolventes/ruido CMS y vectores/tiempos DSP/ADPCM
   contrastados con hardware. Hay funciones implementadas con cobertura parcial;
   no se consideran ausentes ni completamente certificadas.

## Fases posteriores, fuera de la autorización de esta etapa

- Integrar CPU, 8237, PIC, memoria y backend en una máquina; cablear el menú
  real de perfiles y ejecutar drivers/diagnósticos DOS autorizados de extremo
  a extremo. El contrato de selección ya existe; el menú visible aún no.
- Elegir placa/FPGA, resolver CDC e I/O externos cuando proceda, ejecutar fitting
  y cierre de temporización y finalmente comparar con hardware. No hay bitstream
  ni programación de placa en esta etapa.

En MiSTer u otra FPGA se conserva la conducta visible y la respuesta sonora
relevante. No hace falta convertir alimentación, conectores ni entrega de
potencia en modelos separados cuando esos elementos no existen en el destino.
La política está en `fpga-fidelity-scope.md`; cualquier respuesta equivalente
opcional de la salida original debe declarar carga y límites.

Las referencias, firmware y OlivettiPCS86 permanecen sin cambios. No se publica ni
redistribuye firmware. Los informes de área siguen siendo Analysis & Synthesis,
sin fitting, Fmax ni validación de placa.
