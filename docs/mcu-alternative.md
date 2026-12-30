# Alternativa MCU para priorizar fidelidad

Actualización posterior: `profiles.md` documenta el selector preparado para menú
y la corrección de IRAM. La envoltura actual usa RAM en registros con borrado
en reset de máquina y conservación en reset DSP. El aviso 276027 y los recursos
descritos más abajo son el registro de la revisión anterior; los resultados
actuales corresponden a `profiles-validation.json`.

## Decisión y perfiles

La petición posterior del usuario cambia el criterio: se prepara una alternativa
con microcontrolador y su firmware, conservando el prototipo por comandos como
referencia de comparación. No se modifica OlivettiPCS86 ni el clon Snark Barker.

**El HEX alternativo y el firmware Creative no son el mismo programa.** Se
ensamblaron en work/ las dos fuentes publicadas en
[schlae/sb-firmware](https://github.com/schlae/sb-firmware), commit
`a45580807f0aaec4469977e6b8a9d32f060319c9`, y se compararon estáticamente:

| Perfil | Procedencia | Resultado comprobado |
|---|---|---|
| Snark Barker `sb.hex` / Anchor | `anchor_modded.asm`: clon Protac AV202P3/Anchor, adaptado por TubeTime a conexiones SB | Iguales los 4095 bytes poblados; imagen canónica de 4 KiB idéntica. Versión ejecutada: 2.01 |
| Creative | `sbv202.asm`: desensamblado publicado del DSP Creative 2.02 | 3864 bytes diferentes frente al HEX Anchor, rellenando con FF la posición no poblada; versión ejecutada: 2.02 |
| DSP 1.xx de una SB 1.0 de 1989 | No se ha obtenido aquí una imagen identificada de esa revisión | No se anuncia reproducción exacta de esta versión |

El hash de la imagen canónica Anchor de 4096 bytes, con FF para la posición no
poblada, es `b1aa3b2bcd0747dd61a68bbd626559d780ae7440dc758789351acbeccb051ad4`.
Es distinto del SHA-256 del archivo Intel HEX textual. El informe estático
`mcu-evidence/firmware-identity.json` no contiene bytes de firmware.

Para acercarnos al comportamiento de **Creative 2.02**, el perfil preferente
es esa ROM sobre una MCU compatible, con sus latches y periféricos. Para
reproducir la opción de construcción con 89S51 de Snark Barker, el perfil
correcto es Anchor 2.01. Ninguno convierte la placa en una SB Pro 2.0. Queda
pendiente comparar con capturas de una tarjeta y revisión de DSP concretas.

## Núcleo escogido y licencias

Se evaluaron documentalmente OpenCores OC8051 y el camino Oregano. No se han
sintetizado ni certificado aquí; no se seleccionaron por mera compatibilidad
de instrucciones. El [mantenedor de JTCores registró problemas de temporización
de Oregano](https://github.com/jotego/jtcores/issues/1521). Que la incidencia esté
cerrada no prueba por sí mismo exactitud de una revisión arbitraria de ese core.

La alternativa usa **JT8051**, fijado al commit
`f64dbe2fd4a93df954d74248bf65b4abe8d97a57` de
[jotego/jtcores](https://github.com/jotego/jtcores/tree/master/modules/jt8051).
Su README y microcódigo especifican 12 enables de oscilador por ciclo máquina.
Se inspeccionaron los seis módulos Verilog y sus avisos individuales
**GPL-3.0-or-later**, el YAML y el generador. Los módulos se usan sin modificar.
`mcu-evidence/core-provenance.json` conserva rutas y SHA-256 de esos insumos.

La envoltura nueva `rtl/mcu/sb_mcu.sv` y su testbench son GPL-3.0-or-later;
`sb_mcu_bridge.sv` es MIT y puede reutilizarse por separado. El generador y su
microcódigo también mantienen GPL. El código anterior por comandos conserva
MIT. La licencia GPL no concede derechos sobre las ROM evaluadas.

La afirmación de licencia general de Snark Barker no resuelve la autoría y
redistribución del firmware. El uso local aquí responde a la petición expresa
de evaluar la alternativa por fidelidad; los HEX, BIN y MEM de firmware no se
incluyen en fuente entregable ni ZIP. No se ejecutó SBDIAG.EXE ni se programó
ninguna placa. No se publicó ni se envió material a otros chats.

## Qué se ha construido

`sb_mcu.sv` compone JT8051, 128 bytes de RAM interna síncrona y un enable de
oscilador de 12 MHz calculado desde el reloj del sistema. JT8051 necesita un
ciclo de sistema inactivo entre enables: se admiten relojes de 24 a 500 MHz,
incluidos 28,125 y 50 MHz. No se crea un segundo dominio de reloj.

La ROM de programa queda **externa**, con dirección de 16 bits y lectura
síncrona en los enables indicados por `oscillator_enable`. La ROM de 4 KiB no
está incorporada al RTL ni a su cifra de área. El banco local presenta una
ventana de 4 KiB repetida; otras lecturas fuera de rango requieren definir un
perfil de hardware antes de validar checksum de ROM o comandos no documentados.

`sb_mcu_bridge.sv` representa los dos registros unidireccionales y flags DAV,
busy, reset DSP, latch DRQ y latch IRQ. **No contiene decodificación de comandos
DSP**: esas instrucciones las interpreta el programa ejecutado por la MCU.
P1 controla el DAC; P2 aporta mute, comparador y DAV; P3 controla IRQ, busy, DMA
enable, solicitud DMA y UART. INT0/INT1 y entradas de contador reciben la
realimentación de los pines correspondientes. MOVX se adapta al mailbox con un
dato de lectura registrado y retenido durante la instrucción.

Esto último es necesario: una vez libre el mailbox, el host puede escribir el
siguiente byte antes de que termine MOVX. Una versión de control que alimenta
el dato vivo, en lugar de retener el leído, falla al escribir/leer E4/E8. La
prueba comprueba que el valor del registro de test no se sustituye por E8.

La arquitectura sigue el [esquema y la explicación del autor](https://tubetime.us/index.php/2019/01/19/sound-blaster-1-0-principles-of-operation/)
y el mapeo de pines en `Sb202Spec.md`. La RAM se conserva durante reset DSP,
como exige el uso de estado para arranques cálidos en los programas evaluados.
No se modelan retardos nanosegundo a nanosegundo de los componentes TTL.

## Interfaz de la alternativa

Conserva la interfaz directa de bytes usada por el prototipo: base configurable,
lectura/escritura por strobe de un ciclo, PCM firmado de 16 bits y señales IRQ
y DMA. Se añaden `rom_addr`, `rom_data`, `oscillator_enable`, `midi_rx`, `midi_tx`
y una entrada de comparador `mic_less_than_dac`. No hay ADC físico implícito.

El sistema debe mantener la base estable mientras esté activo, muestrear las
lecturas combinacionales y entregar un solo byte por `dma_req && dma_ack`.
La transferencia corresponde al mailbox; el instante de actualización del DAC
depende ahora de las instrucciones que ejecuta el firmware después de recibirlo.
Los accesos CPU y DMA que escriben al mismo mailbox deben arbitrarse fuera.
Se diagnostica sobrescritura mediante `mailbox_overrun`; no es un registro DSP.
Se admite únicamente DMA de reproducción en este puente inicial: faltan el
canal de datos saliente y handshakes de grabación hacia memoria.

El reset del sistema deja la MCU retenida hasta que el host escribe cero en
base+06. Un pulso DSP 1→0 reinicia la CPU y los latches, conservando IRAM.
La respuesta AA y la versión vienen del firmware. Las interrupciones de host
se capturan en la subida de IREQUEST, correspondiente al clock del 74LS74 U26;
DREQUEST se captura en subida, con habilitación por DMA_EN y liberación al ack.
El reconocimiento IRQ ocurre al leer base+0E. Las coincidencias que duran menos
de un ciclo y las prioridades analógicas de clear/set necesitan validación
contra el circuito antes de declarar exactitud eléctrica.

## Validación y límites

La batería compara ambos perfiles con 50 y 28,125 MHz. Comprueba arranque/AA,
versión, E0, E4/E8, DAC directo, polaridad PCM, DMA single-cycle de tres bytes,
IRQ final, F2, dos bloques autoinit 48/1C, reconocimiento sin detener el flujo,
cadencia del oscilador y reset posterior. Los resultados completos se conservan
en `mcu-validation.json` al cerrar la evaluación, con hashes de fuentes.

Dos controles negativos deben fallar en comprobaciones concretas: reconocer
IRQ desde el puerto incorrecto y conectar MOVX al dato vivo. También se repite
la batería anterior por comandos con sus controles negativos.

**Ejecutar firmware original aumenta lo que se conserva del software, pero
no demuestra por sí mismo fidelidad completa.** JT8051 se describe como perfil
HMOS 8051/8751; el [AT89S51 real](https://ww1.microchip.com/downloads/en/DeviceDoc/doc2487.pdf)
añade funciones CMOS, watchdog y otros registros que no se reproducen aquí.
No se afirma equivalencia completa de ambos silicios. Aún faltan comparación de
trazas/ciclos y fases de puerto contra hardware, pruebas extensas de opcodes,
ADPCM con vectores independientes, high-speed, MIDI/UART, ADC y DMA de captura,
RAM inicial no nula, arbitraje real 8237/PIC y filtros analógicos. Ni la CPU
principal de OlivettiPCS86 ni su OPL2 forman parte de este banco.

No hay fitter, cierre temporal, prueba en placa ni bitstream. La síntesis de la
alternativa usa ROM externa: hay que sumar los recursos de su ROM de programa
y del sistema integrado. No comparar esta cifra directamente con el prototipo
de comandos como si cubrieran el mismo conjunto de funciones.

Medición aislada final, Quartus 21.1: Cyclone V 5CSEBA6U23I7 estima 2006 ALMs,
401 registros, 1024 bits de RAM y 1 bloque DSP; Cyclone IV E EP4CE55F23C8 usa
4149 LEs, 401 registros, 1024 bits de RAM y 1 elemento multiplicador de 9 bits.
La ROM de programa de 4 KiB se excluye expresamente. Los informes detallados y
avisos se incluyen como evidencia; no se interpreta el campo ALM N/A del resumen
previo al fitter como un resultado de ajuste.

El informe Cyclone IV emite Warning 276027: infiere la IRAM como RAM dual-clock
desde lógica síncrona y advierte que read-during-write puede diferir del RTL.
El módulo usa un único `clk`, pero esto no autoriza a ignorar el aviso. Es un
punto pendiente de implementación: especificar/verificar la memoria física y
su modo de lectura durante escritura, y simular la implementación resultante
antes de programar la placa. Los ensayos actuales verifican el RTL; no garantizan
la semántica de esta RAM inferida. Se conservan los informes completos.

## Reproducción

La [guía de firmware](firmware.md) detalla cómo obtener los archivos fijados,
compilar AS31, ensamblar Creative y comprobar hashes textuales y binarios.
El [manifiesto](firmware-provenance.json) diferencia LF y CRLF y contiene
únicamente metadatos de procedencia.

Clonar `https://github.com/jotego/jtcores.git` en `reference/jtcores`, seleccionar
el commit fijado y disponer de los directorios `modules/jt8051` y
`modules/jtframe/src/jtframe/ucode`, junto con `go.mod` y `go.sum` de jtframe.
Con un Go oficial instalado, generar el microcódigo sin ejecutar scripts upstream:

```powershell
python tools/prepare_mcu.py --output build/mcu-deps --go RUTA/go.exe
```

El preparador comprueba el pin, avisos de licencia y dependencias Go con el
go.sum upstream, y conserva un manifiesto. Esta sesión descargó el Go oficial
1.27.2 para Windows amd64 verificando SHA-256 contra los metadatos HTTPS de
go.dev: `1314008898bd40df77af4b014f777f08873dbdfbcd3d92308728ee03304fe04f`.
Go, sus cachés y los binarios del generador permanecen en work/ o build/.

Para un HEX local de procedencia conocida, no incluido en la entrega:

```powershell
python tools/test_mcu.py --output build/anchor-local --firmware RUTA/sb.hex --minor 1
python tools/test_mcu.py --output build/creative-local --firmware RUTA/sbv202.hex --minor 2
python tools/qualify_mcu.py --output build/comparacion --creative RUTA/sbv202.hex
python tools/synthesize_mcu.py --output build/area-mcu
```

La comparación estática se reproduce con `tools/firmware_identity.py`. Para la
evidencia de esta sesión se compiló AS31 desde el espejo fuente
`igormichalak/as31`, commit `9ec8aae078b27f3f0efb10aca2f28eb210a29d4f`, tras
inspeccionar sus lecturas/escrituras y ausencia de ejecución de comandos. Se
generó el parser con Bison y se compiló C con el GCC ya instalado. No se usó un
ejecutable precompilado del repositorio. El ensamblado se realizó sobre copias
en work/, sin cambiar los originales, y ni el ensamblador ni las ROM resultantes
se incluyen en la entrega. Las herramientas Verilator/Quartus mantienen la
procedencia documentada en `toolchain.md`.
