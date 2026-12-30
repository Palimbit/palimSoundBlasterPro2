# Investigación y decisión de arquitectura

Actualización por la petición posterior de fidelidad: la decisión de primera
etapa descrita aquí se conserva como historial. `mcu-alternative.md` documenta
la nueva alternativa ejecutable basada en JT8051, la identificación estática
del HEX como Anchor y la evaluación local de ambas ROM. Las exclusiones de
firmware del paquete público permanecen vigentes.

Consulta: 17 de octubre de 2026. Se separan documentación del hardware,
observaciones de repositorios, decisiones propias y resultados de herramientas.

La continuación ADPCM se documenta en `fidelity.md`: estímulos propios,
vector aritmético limitado y comparación con un binario FFmpeg identificado
por versión/hash. No se ha copiado su decodificador ni firmware a las fuentes.
Los resultados anteriores de este documento se conservan como historial.

## Qué es la referencia

El [repositorio de Eric Schlaepfer](https://github.com/schlae/snark-barker), fijado
en `56ed836bd18a120ae084216a1a2f9f8f1fc77076`, describe una réplica física de
Sound Blaster 1.0. Sus afirmaciones de compatibilidad corresponden a esa tarjeta,
no a este prototipo. README distingue el DSP reemplazable, incluso un chip de
SB 2.0, del resto de la placa. `Sb202Spec.md` describe firmware **2.02**; que esté
en este repositorio no convierte la tarjeta en una SB Pro 2.0.

Se inspeccionaron README, especificación, esquema KiCad, BOM, cabeceras de la
biblioteca, diagnósticos fuente, listas de los archivos comprimidos y estructura
del HEX. `docs/reference-inventory.json` registra los **53 archivos rastreados**,
sus tamaños, SHA-256, indicios de licencia y decisión de reutilización. No se
ejecutó SBDIAG.EXE ni firmware; no se extrajo ni reprodujo TADA.WAV.

Del esquema `SnarkBarker.sch`, confirmado por BOM y especificación:

| Bloque observado | Consecuencia para FPGA |
|---|---|
| U MCU 805X, cristal 12 MHz, puerto P1 a DAC0..7 | El denominado DSP es un microcontrolador, no un acelerador PCM independiente |
| MC1408/DAC0808 y comparador LM393 | DAC y ADC por aproximación sucesiva son circuitos separados; ADC no aparece automáticamente al portar comandos |
| 74LS374, 74LS74, 74LS138/139/244/245 | Latches, flags, decode y lógica IRQ/DMA deberán representarse o abstraerse explícitamente |
| DAV_PC, DAV_DSP, DSP_BUSY, ~DSP_READ, ~DSP_WRITE | Mailboxes y busy son parte visible del protocolo host |
| DREQUEST, DRQ1, ~DACK1, ~DMA_EN, IREQUEST, IRQ2/3/5/7 | La referencia pide DMA canal 1 y enruta IRQ por jumpers |
| YM3812 y YM3014B | Síntesis OPL2 y DAC FM, independientes del DAC PCM |
| Dos SAA1099, NE558, joystick/MIDI | CMS, joystick y MIDI son funciones adicionales aún ausentes |
| MUTE_EN, filtros, amplificadores y potenciómetro | El PCM firmado no reproduce respuesta analógica, ganancia ni antipop |

No se ha reconstruido una netlist eléctrica completa ni medido la tarjeta real.
Los nombres anteriores son observaciones del esquema y especificación, no
conclusiones obtenidas de un emulador software.

## Licencias y materiales

README afirma CC BY-SA 4.0 para el trabajo. Sólo README, sbdiag/README.md y
sbdiag/SBDIAG.CPP tienen una declaración explícita verificada en ese propio
archivo. Los diseños y recursos restantes se registran con la declaración de
raíz, sin atribuirles automáticamente una licencia independiente comprobada.

`firmware/sb.hex` es Intel HEX, con checksums de registros válidos y 4095 bytes
poblados dentro de 0000h–0FFFh. Esto sólo comprueba formato y contenido estático:
no prueba autoría, licencia, identidad exacta, inocuidad de ejecución ni versión.
No hay licencia embebida ni fuente correspondiente en el clon. Se conserva
únicamente como parte intacta de la referencia local, fuera del paquete propio.

El [repositorio sb-firmware del mismo autor](https://github.com/schlae/sb-firmware)
explica que sus ensambladores proceden de desensamblados de tarjetas y pueden
recrear el código original. Su descripción educativa no establece permiso para
redistribuir firmware propietario. Se consultó el README; no se copió ni se
ensambló ese código. No se puede afirmar sin más que sb.hex sea idéntico a uno
de esos archivos.

SBDIAG.CPP es una referencia documental con atribución propia CC BY-SA 4.0.
SBDIAG.EXE no se verificó contra una compilación reproducible ni sus librerías;
no se ejecuta. TADA.WAV carece de procedencia independiente establecida.
Las bibliotecas KiCad pueden incluir símbolos de procedencia externa: no se
relicencian aquí. Archivos ZIP sólo se inventariaron, no se instalaron.

Ninguno de estos archivos forma parte del HDL, pruebas ni entrega reutilizable.
Todo el código nuevo se escribió para este proyecto bajo MIT, con aviso que
excluye expresamente reference/. La consulta del hardware no autoriza a copiar
sus planos bajo MIT. No se ha publicado nada.

## DSP/8051 frente a comandos propios

| Alternativa | Ventaja esperada | Coste o incertidumbre |
|---|---|---|
| Softcore 8051 + ROM original + latches equivalentes | Potencial para conservar comandos poco documentados y peculiaridades de ISR | Derechos del firmware sin resolver; falta elegir y auditar core, GPIO, MOVX, timers y UART. La compatibilidad depende de ciclos y latencias, no sólo del juego de instrucciones |
| 8051 + firmware nuevo | Mantiene una arquitectura cercana sin ROM original | Hay que implementar tanto firmware como periféricos y auditar la licencia del core; la fidelidad no viene dada por utilizar 8051 |
| Máquina de comandos HDL propia | Protocolo verificable sin ROM, interfaz clara y pequeña, etapas incrementales | Cada comando y peculiaridad debe implementarse y contrastarse; una versión DSP respondida no garantiza compatibilidad completa |

Se elige la tercera alternativa para la primera etapa. La decisión se apoya en
la separación física de mailboxes, DMA y DAC documentada por el esquema y
`Sb202Spec.md`, y en que no existe un HDL reutilizable en el clon. La síntesis
de este subconjunto demuestra un coste moderado. **No** se ha sintetizado un
8051 equivalente ni se puede afirmar una ventaja cuantificada de área frente a
él. La opción 8051 queda abierta si se obtiene firmware autorizado, un core
auditado y pruebas de temporización que justifiquen el cambio.

La [guía de programación de Creative, edición 1996](https://www.phatcode.net/res/243/files/sbhwpg.pdf)
es una fuente primaria del protocolo, aunque se conserve en un espejo. Se
consultaron capítulos 2, 3 y 6: reset/AA, busy/data-ready, PCM unsigned, cuenta
menos uno y comandos clásicos. La conducta de pausa de D1/D3 en DSP 1.xx también
figura allí. No se reprodujo su código de ejemplo. `Sb202Spec.md` sirve como
investigación del autor sobre 2.02, no como garantía para todas las revisiones.

## Compatibilidad real de esta entrega

La tabla completa del subconjunto y sus tiempos están en `interface.md`.
Se responde versión 1.05 para experimentar con el grupo antiguo de comandos;
el número **no constituye una certificación** de DSP 1.05. Se comprueban las
operaciones implementadas mediante transacciones sintéticas, sin juegos,
drivers DOS, CPU emulada ni capturas de la tarjeta original.

Faltan ADPCM, autoinit 1Ch/48h/DAh, grabación ADC, MIDI, CMS, joystick,
comandos de test E2/E4/E8/Fx, consulta de altavoz D8h y high-speed. Tampoco hay
mezclador SB Pro/16, estéreo, DMA de 16 bits ni OPL3. Un comando desconocido
activa `unsupported` pero no conoce cuántos argumentos descartar: sus bytes
posteriores pueden interpretarse como nuevos comandos. Una integración debe
evitar esos modos o resetear tras detectarlos; no prometer degradación segura
de un flujo de comandos arbitrario.

Falta la cola/sombra de longitudes para encadenar 14h durante un bloque en
marcha. Un nuevo bloque sustituye el previo. No se modelan ciclos exactos 8051,
latencias de busy/ISR, arranque de reset, rampa de mute, límites de velocidad
dependientes de versión ni comportamiento analógico. TC=255 se usa para
acelerar pruebas de estrés, no para atribuir reproducción de 1 MHz al hardware
original. No hay antialiasing ni resampling: el mezclador futuro deberá elegir
cómo consumir la señal retenida, además de fijar ganancia y filtro.

## Continuación ordenada

1. Mantener el subconjunto, añadir pruebas de concurrencia y especificar la
   cola de bloques 14h. Contrastar cadencias y busy con capturas de hardware.
2. Implementar ADPCM y pruebas con vectores de procedencia clara antes de
   anunciar compatibilidad DSP 1.xx amplia.
3. Añadir autoinit sólo con una política explícita de versión 2.xx y pruebas de
   IRQ por bloque, DA, pausa y DMA con errores. MIDI/ADC/CMS se evalúan aparte.
4. Integrar en una copia autorizada de OlivettiPCS86: CPU/8237/PIC reales, mixer
   saturado, clocks y arbitraje existentes. Conservar intacta su referencia
   actual y coordinar antes de tocar trabajo compartido.
5. Síntesis y ajuste del sistema completo en ambos dispositivos, restricciones
   de reloj/CDC e I/O reales; después prueba de sonido y drivers en placa.

DE10-Nano con SDRAM 128 MB y EP4CE55 son destinos previstos. En esta etapa no
hay acceso directo a SDRAM, asignación de pines, bitstream ni programación JTAG.
