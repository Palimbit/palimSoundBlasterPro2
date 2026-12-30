# Contrato de interfaces — revisión 1

Todas las señales pertenecen a `clk`. `reset_n` se muestrea en flanco positivo;
las salidas externas quedan además enmascaradas durante reset/disable.
`CLOCK_HZ` debe coincidir con el reloj real, entre 1 y 500 MHz. No se crean relojes
derivados: un acumulador produce un enable medio exacto de 1 MHz. Con 28,125 MHz,
los enables alternan entre 28 y 29 ciclos. La cuantización es de un ciclo.

## Módulo directo sb_dsp

| Señales | Contrato |
|---|---|
| `enabled`, `io_base[15:0]` | Configuración estable durante uso. Cambiar base con la tarjeta desactivada; base alineada a 16, como 220h/240h, sin envolver 16 bits |
| `io_read`, `io_write` | Strobes mutuamente excluyentes. Cada ciclo alto es una transacción distinta; no conectar directamente un nivel ISA de varios ciclos |
| `io_addr`, `io_wdata` | Dirección completa de 16 bits y dato estable antes del flanco |
| `io_selected`, `io_rdata` | Selección y dato combinacionales; muestrear lectura antes del flanco que provoca sus efectos |
| `dma_req` | Nivel activo alto, retenido hasta aceptación o pausa/reset |
| `dma_ack`, `dma_data` | Se acepta exactamente un byte cuando `dma_req && dma_ack` en un flanco. El adaptador debe emitir un pulso por byte y garantizar que la lectura de memoria ya terminó |
| `irq` | Nivel activo alto retenido hasta lectura base+0Eh o reset. Si coincide un fin de bloque con reconocimiento, prevalece el nuevo evento |
| `pcm[15:0]` | Dato firmado retenido: `(unsigned_sample - 128) * 256`, rango -32768 a 32512 |
| `pcm_valid` | Pulso tras actualizar DAC, también en silencio y con altavoz muteado; mute/reset/enable pueden cambiar pcm sin pulso. El mezclador debe observar continuamente pcm |
| `unsupported`, `underrun` | Diagnósticos persistentes hasta reset/disable; no son registros históricos DSP |

Puertos exactos, sin alias adicionales: `base+06` reset (bit 0), `base+0A` lectura
de respuesta, `base+0C` escritura de comandos/datos y lectura busy (bit 7),
`base+0E` lectura data-ready (bit 7) y reconocimiento IRQ. Los bits inferiores de
estado son 7Fh; no atribuirles significado. Una lectura vacía devuelve FFh.
Un strobe simultáneo de lectura/escritura no produce efectos.

La tarjeta arranca muteada. El reset del sistema no entrega AA automáticamente:
el software debe escribir 1 y después 0 en base+06. En hardware histórico el
software espera al menos 3 us; esta implementación admite inmediatamente el 0,
no reproduce la latencia de arranque del microcontrolador. Mientras el reset
DSP está alto, busy está activo y no se aceptan comandos. La respuesta AA
bloquea nuevas escrituras hasta que se lee.

## Comandos disponibles

| Comando | Parámetros y comportamiento |
|---|---|
| 10h | Un byte DAC directo unsigned |
| 14h | Longitud menos uno, primero bajo y después alto; empieza bloque mono DMA |
| 40h | Constante TC; período de muestra `(256-TC)` us |
| 80h | Longitud menos uno, bajo/alto; silencio temporizado con IRQ final, sin DMA |
| D0h / D4h | Pausar / continuar DMA; conserva petición pendiente y contador |
| D1h / D3h | Activar / mutear PCM; ambos pausan DMA siguiendo la conducta DSP 1.xx documentada; D4 reanuda |
| E0h | Un byte; responde complemento bit a bit |
| E1h | Devuelve 01h, 05h, una consulta de versión exploratoria |

No se admite un nuevo comando mientras hay respuesta pendiente; busy bit 7
permite al host esperar. Los parámetros de comandos se aceptan en ciclos
sucesivos si busy está libre. Leer data-ready no consume la respuesta, leer
base+0A sí. Dos bytes de versión caben en un buffer de dos registros.

El primer deadline ocurre después de 256-TC enables; como el enable de us ya corre, su fase inicial
puede anticiparlo menos de 1 us. Después los deadlines están separados por
256-TC us. Una petición DMA aceptada actualiza DAC; la última genera IRQ y
termina el bloque. Una respuesta de memoria tardía deja la petición activa y
retiene el DAC, sin inventar bytes ni alcanzar la posición perdida. Si pasa
otro deadline sin respuesta, se activa underrun. Si un deadline coincide con
la aceptación de un byte pendiente y quedan muestras, se conserva la petición
del nuevo deadline. No se está modelando la duración de las ISR del 8051.

La pausa suspende el contador de muestras y enmascara la petición; no borra
bytes restantes. Un comando de pausa o la programación del último byte de una
nueva longitud enmascara combinacionalmente dma_req antes del flanco; un ack
coincidente no se acepta, conforme al mismo handshake visible. El puente debe
retener cualquier dato de memoria ya leído hasta una aceptación efectiva, o
cancelarlo explícitamente ante reset/disable o sustitución del bloque. Un nuevo
bloque sustituye al anterior: no se conserva una longitud en sombra. DAC directo
escrito a la vez que un byte DMA prevalece en el DAC, aunque se consume el byte
DMA; el software debe detener DMA antes de usar DAC directo.

## Adaptador sb_byte_bus

Reconoce únicamente E/S de los cuatro puertos con `req_addr[19:16]==0` y
`req_inta==0`. Usa ready/valid: una transacción se acepta en un flanco cuando
`req_valid && req_ready`. Devuelve un pulso `rsp_valid` durante el ciclo siguiente,
sin error local; no acepta otra transacción durante ese ciclo. No hay rsp_ready:
el consumidor siempre debe aceptar la respuesta. Una petición mantenida puede
ser aceptada otra vez al quedar libre el bus, conforme a ready/valid.

`next_*` conecta el siguiente periférico. Los puertos OPL2 388h/389h pasan por
esa ruta. Puertos SB FM base+08/+09 quedan sin implementar; un adaptador futuro
podrá dirigirlos al OPL2 ya existente después de revisar su temporización.
El sistema admite una sola transacción pendiente global; una respuesta de un
periférico anterior debe drenar antes de iniciar otra. No hay identificadores
de transacción ni soporte para respuestas concurrentes fuera de orden.

Disabled conserva el decode de puertos DSP en este shell para responder FFh a
lecturas y no causar un fallo del backend. El módulo directo desactiva su
selección. El shell copia las respuestas en el flanco antes de reconocer IRQ
o consumir un byte. No añade dominio de reloj CPU.

## Conexión futura a OlivettiPCS86

Referencia consultada: commit `79f77377df80c7f696925c84900b86d018a3c4f9`.
No se cambió ningún archivo ni se lanzó ninguna compilación allí.

1. Insertar el shell en la cadena de bytes normalizados del reloj de servicio,
   preservando exclusión INTA y el único acceso pendiente.
2. Conectar `dma_req` al canal 1 del 8237 para el perfil Snark Barker original.
   La referencia eléctrica usa DRQ1/DACK1; otras rutas son una configuración del
   sistema, no otra funcionalidad del DSP. Evitar compartir canal con disquete.
3. Adaptar la interfaz DMA existente `device_valid && device_ready` para que una
   lectura RAM de memoria-a-dispositivo complete antes del pulso `dma_ack`.
   No conectar DACK ISA activo bajo ni TC directamente como strobes de byte.
   El DSP termina por su propia cuenta; el 8237 tiene contador independiente.
   El sistema debe programar ambas longitudes y diagnosticar desacuerdos.
4. Pasar `irq` a la entrada PIC elegida (normalmente IRQ5/7) y comprobar flancos,
   enmascaramiento y nueva interrupción después de reconocer la previa.
5. Sumar PCM mono al mezclador Speaker+AdLib con extensión de signo y
   saturación, definiendo ganancia para evitar recorte. D1/D3 sólo mutearán PCM.
6. Mantener SDRAM de 128 MB, cruces de reloj, arbitraje de CPU/vídeo y memoria en
   los módulos existentes. El periférico no reserva SDRAM ni implementa un 8237.

El shell tiene un formato parecido al bus observado, pero aún no se ha probado
con el 8237, PIC, CPU ni mezclador reales de OlivettiPCS86. No es una integración
lista para cargar. No hay QSF de pines para DE10-Nano ni para la placa EP4CE55.
