# Ampliación de la tarjeta digital

18 de octubre de 2026. Esta etapa añade una composición local de tarjeta;
no sustituye los módulos DSP previamente medidos ni modifica OlivettiPCS86.
El objetivo sigue siendo reproducir Snark Barker/Sound Blaster 1.0 con DSP
intercambiable, no convertirla en una SB Pro/16.

Continuación posterior: `opl.md` documenta la conexión local del OPL2 real y
la espera ISA. La lista de pendientes y la síntesis de este documento
corresponden al hito anterior a esa conexión y se conservan como historial.

## Arquitectura implementada

`sb_card_isa` conecta un adaptador ISA **síncrono** a `sb_card`. Los ciclos
IOR/IOW de varios relojes producen una sola transacción. El adaptador retiene
el dato leído hasta terminar el ciclo, incluso después de consumir el mailbox
o bajar DRQ. AEN excluye accesos CPU y DACK habilita transferencias DMA con AEN
activo. Se exige un intervalo inactivo muestreado entre ciclos; dirección y
datos de escritura deben mantenerse estables. Rechaza IOR e IOW simultáneos
y direcciones CPU por encima de 16 bits. No incluye sincronización de entradas,
wait states, negociación de bus, pines, transceptores ni tolerancia a 5 V.

Se conserva `sb_card` como interfaz normalizada para un futuro bus de máquina.
Todos sus strobes deben durar un reloj; CMS requiere un reloj inactivo entre
escrituras. Los relojes DSP y CMS son habilitaciones del reloj común. Cualquier
cruce entre dominios CPU/DMA/audio debe resolverse fuera de estos módulos.

Los perfiles son Creative 2.02, Anchor 2.01, HDL experimental y desactivado.
`requested_profile` se captura únicamente con reset global. Un reset DSP por
puerto no cambia de perfil, no borra IRAM y no reinicia CMS ni gameport.
El consumidor puede comparar `requested_profile` con `active_profile` para
mostrar el cambio pendiente. No se han asignado bits OSD ni creado un menú
en OlivettiPCS86. El perfil experimental conserva su subconjunto y carece de ADC
y MIDI; elegirlo no activa esas prestaciones.

`sb_card_mcu` y `sb_card_bridge` son compañeros separados de las composiciones
anteriores. El puente usa el sentido del ciclo DMA, sin interpretar comandos:

| Ciclo con DACK | Acción |
|---|---|
| IOW, memoria hacia tarjeta | Llena el mailbox del DSP y reconoce DRQ |
| IOR, tarjeta hacia memoria | Entrega el mailbox del PC, vacía DAV_PC y reconoce DRQ |

Reconocer una captura nunca introduce un byte en el mailbox de comandos.
La prioridad entre IRQ nueva y reconocimiento conserva el comportamiento
anterior: gana la nueva IRQ. El 8237, memoria y PIC todavía son modelos de
prueba, no componentes de una máquina completa conectada.

## Captura y MIDI

La entrada `adc_sample` representa el voltaje instantáneo como unsigned de
8 bits. El comparador ideal devuelve `adc_sample < DAC`. El firmware ejecuta
la aproximación sucesiva sobre su P1 real y controla el mute; no hay un
decodificador que fabrique respuestas ADC. La descripción MIC_COMP y la
secuencia de captura están documentadas en la [especificación de la referencia](https://github.com/schlae/snark-barker/blob/56ed836bd18a120ae084216a1a2f9f8f1fc77076/Sb202Spec.md).

Se prueban los 256 códigos estáticos mediante 20h; DMA 24h de 1 y 257 bytes;
autoinit 2Ch con dos bloques de 3 bytes; captura rápida 99h de 3 bytes y 98h
con dos bloques de 3. Cada ejecución transfiere **273 bytes de captura**.
Se comprueba retención de DRQ/dato cuando se retrasa DACK y ausencia de
contaminación del mailbox de entrada. También pasa reproducción 14h por
el adaptador ISA. La entrada permanece constante por bloque en estas pruebas;
todavía falta una señal variable y contraste de temporización con placa.

MIDI utiliza el UART de JT8051 y el firmware existente. Se decodifica el pin
TX como 8N1 a 31.250 baudios y se genera RX por bits, sin inyectar bytes dentro
del MCU. Pasan escritura 38h, UART 34h, recepción de 16 bytes antes de vaciar
la cola, un byte con interrupción 35h y salida de UART mediante reset DSP.
Un E1h enviado durante UART sale por MIDI como dato. Esto es SB-MIDI; no
implementa MPU-401. Faltan timestamp, desbordamientos y modos de polling.

## CMS, OPL2, gameport y salida de audio

CMS usa **dos SAA1099 de Sorgelig sin modificar**, con aviso propio
GPL-2.0-or-later, basados en trabajo de Miguel Angel Rodriguez Jodar y Dave
Hooper. Se elige GPL-3.0-or-later para las composiciones compatibles con JT8051.
Repositorio, commit y SHA-256 están en `cms-dependency.json`; el archivo
[original fijado](https://github.com/MiSTer-devel/SAM-Coupe_MiSTer/blob/9888045b41b0a9a51cf6a1c56dc7fde6d3e9d264/rtl/saa1099.sv)
se conserva fuera de los paquetes propios. `tools/prepare_cms.py` recupera
únicamente ese archivo y su licencia, con verificación de hash.

El reloj CMS nominal es 7.159.090 Hz, generado por acumulador. Es la mitad
nominal de 14,31818 MHz, sin crear otro dominio. `INTERNAL_CMS=1` es el valor
por defecto y se usa en síntesis y las pruebas CMS. `INTERNAL_CMS=0` permite
usar bloques externos o modelos de bus; se usa para aislar la batería MCU y
comprobar la mezcla con valores conocidos. **Por defecto los dos motores CMS son internos**.

Las pruebas de CMS atraviesan ISA y la salida de audio. Incluyen 48 casos de
tono: los 12 canales, frecuencia 0/255 y octava 0/7; se mide el semiperiodo
contra `(511 - frecuencia) * 2^(8 - octava)` habilitaciones. La relación de
divisores se contrasta con la documentación del chip incluida en el
[manual técnico de MGT](https://github.com/stefandrissen/sam-coupe-technical-manual/blob/main/techmanual.md#philips-saa1099-sound-chip).
También pasan ocho pruebas de actividad de ruido, ambos chips simultáneos,
panorama, mute global y desactivación. El ruido sólo tiene prueba de actividad;
las envolventes y la forma exacta del ruido **no están calificadas** frente
a silicio. No se atribuye fidelidad de hardware al núcleo por su procedencia.

OPL2 se encamina al bloque independiente existente: puertos 388h/389h y
base+8/base+9, A0, dato y strobes; sólo el puerto par devuelve estado. Se
prueba el encaminamiento con un modelo de bus, **no se instancia ni copia**
el sintetizador OPL2 de OlivettiPCS86. Falta conectar y validar ese bloque en una
composición autorizada de máquina; no se ha alterado OlivettiPCS86.

La interfaz existente se ha leído mediante `git show` en la revisión fijada
`79f77377df80c7f696925c84900b86d018a3c4f9`, archivo
`rtl/audio/cpu_pcs86_adlib_byte.sv`. Su API es request/response, con
`req_valid/req_ready` y `rsp_valid/rsp_data`, no el puerto combinacional del
modelo OPL usado en esta batería. El adaptador futuro debe remapear ambos
pares de puertos a 388h/389h, retener peticiones hasta aceptación y esperar
la respuesta antes de completar una lectura. También debe respetar sus
256 escrituras de limpieza inicial y conectar `pcm/pcm_valid` con la cadencia
racional existente de 3.579.545/72 muestras/s. El ISA actual necesita una
ampliación de espera para ese contrato; no basta cablear los strobes.
La composición y el sintetizador mantienen sus licencias separadas.
El checkout de contexto ha avanzado a otra revisión por trabajo ajeno;
esta inspección utiliza exclusivamente el objeto Git fijado, sin modificar
checkout, índice, fuentes ni compilaciones.

Gameport ofrece botones activos a cero y cuatro temporizadores en 200h–207h,
incluido 201h. El llamador entrega cuatro duraciones de 24 bits en ticks del
reloj; un eje desconectado queda alto tras dispararlo. Un nuevo trigger carga
las duraciones otra vez. Es un contrato digital, todavía no una reproducción
analógica NE558: faltan conversión de resistencia a tiempo, tolerancias y
comprobación del redisparo. La [hoja de datos Philips del NE558](https://www.farnell.com/datasheets/98161.pdf)
documenta temporización RC y condiciones de trigger, que no se han sustituido
por una fórmula arbitraria en el RTL.

El mezclador suma DSP mono, OPL mono, dos CMS estéreo y auxiliar mono en
19 bits y satura a 16 bits por canal, con enable de muestra y flag de recorte.
Los CMS unsigned se escalan por 64, conservando cero al silenciar. Esa ganancia
es de trabajo; no está calibrada contra resistencias/amplificadores reales.
Faltan eliminación de continua, respuesta de filtros de entrada/salida, AGC,
ganancias, volumen y transitorios. Se debe proporcionar audio ya en el mismo
dominio; no hay resampler ni filtro antialias nuevo.

## Evidencia y reproducción

`card-validation.json`, `cms-validation.json` y `card-evidence/` contienen
hashes de fuentes, resultados, trazas, negativos y síntesis. Los archivos de
ROM locales sólo alimentan la simulación MCU. No se redistribuyen ni se
programa ninguna placa.

```text
python tools/prepare_cms.py
python tools/qualify_card.py --output build/card-NEW --creative work/firmware-compare/sbv202.hex --negative-controls
python tools/qualify_cms.py --output build/cms-NEW --negative-controls
python tools/simulate.py --output build/hdl-card-NEW --negative-controls
python tools/synthesize_card.py --output build/card-area-NEW
```

Se necesitan además las dependencias y microcódigo JT8051 verificados de las
etapas anteriores. Los runners requieren carpetas de salida nuevas y no
descargan firmware. `tools/package_card.py` valida el conjunto antes de crear
la entrega local sin `reference/`, `work/`, `build/` ni binarios/ROM.

La síntesis sólo ejecuta Analysis & Synthesis con Quartus Lite 21.1. El top
`sb_card_isa` contiene DSP, selector, IRAM por registros, puente dúplex, ISA,
gameport, mezclador y **dos CMS**. Excluye ROM externa, OPL2, sistema CPU/PIC/DMA,
filtros y conexiones eléctricas. No hay fitting, Fmax, bitstream ni prueba
de placa. Las entradas de CMS externo se eliminan por optimización en el
modo interno; sus avisos de pines sin uso son esperados. Se preservan los
avisos del código upstream y no aparece el 276027 de RAM ambigua.

## Trabajo que queda para la reproducción completa

1. Conectar el OPL2 existente y probar FM real, incluidos timers/estado y mezcla.
2. Calificar envolventes CMS y ruido con vectores independientes y capturas.
3. Caracterizar filtros, AGC, volumen, ganancia y mute de la sección analógica.
4. Dar a gameport una conversión RC contrastada; verificar redisparo y desconexión.
5. Ampliar captura variable/límites y MIDI polling, timestamp y saturación.
6. Conectar CPU, 8237 y PIC; ejecutar diagnósticos y drivers DOS autorizados.
7. Cuando se autorice la fase de placa: CDC/I/O, fitting, timings y comparación
   mediante osciloscopio. Este paso no se ha realizado en esta etapa local.
