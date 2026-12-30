# Estado del proyecto

[Inicio](../README.md) · [Documentación](README.md) · [Uso](usage.md) · [Arquitectura](xt-target-boundary.md)

Actualizado: **27 de octubre de 2026**.

El proyecto desarrolla una tarjeta Sound Blaster para un **PC XT en MiSTer
y EP4CE55 con DeMiSTify**. La integración experimental PCS86/MiSTer conecta
el cargador HPS/OSD, DMA1/IRQ3 y audio con OPL compartido y volumen del PC Speaker
independiente. Pasan simulaciones, fitting y temporización de las rutas restringidas.
La entrega histórica y las pruebas nuevas deben distinguirse: el core donante
incorporó PCM compacto y carga de BIOS externa, y el propietario comunicó buena
escucha de AdLib, Sound Blaster y PC Speaker. Se importan aquí las fuentes de
audio y su evidencia; no se atribuye esa prueba física al nuevo commit.
[PCM compacto y límites](compact-pcm.md). [Guía MiSTer](mister-integration.md).
«Probado» indica el alcance concreto de la evidencia, no una certificación física.

La preparación como [submódulo](submodule.md) separa fuentes genéricas y
adaptación MiSTer/PCS86. La salida compacta conserva filtros y antialias,
aplica volumen antes de saturar y evita repetirlo en el adaptador.
El [recibo nuevo](submodule-validation.json) identifica las comprobaciones.
No se incluyen BIOS, firmware DSP, dependencias externas ni bitstreams.

## Implementado y ensayado

| Área | Evidencia y límites |
|---|---|
| Composición de producción | Un JT8051, almacén de firmware y un audio seleccionado al compilar, sin prototipo de comandos. Configuración inicial a 50 MHz. [Contrato y evidencia](production.md). |
| DSP/MCU y perfiles | JT8051 fijado, Creative 2.02/Anchor 2.01 locales, mailboxes y selección con reset global. El reset DSP conserva perfil e IRAM. [Perfiles](profiles.md), [tarjeta](card.md). |
| Cargador y memoria de firmware | `sb_firmware_store`, 4/8 KiB, longitud estricta y CRC32, protección durante ejecución y selección con reset global. Rama Intel explícita y modelos del fabricante. Conectado en producción y adaptado a HPS/SD/OSD MiSTer; transporte físico pendiente de placa. [Contrato y pruebas](firmware-store.md). |
| Bus, DMA e IRQ | Interfaz lógica síncrona, DMA en ambos sentidos y espera OPL. Reproducción PCM normal/rápida con bloques hasta 65.536 bytes: 104 casos, 531.064 bytes DMA. El 8237/PIC reales pertenecen al XT. [Límites](limits.md), [OPL](opl.md). |
| ADPCM | Comparación de muestras y bloques con ambas ROM y segundo modelo 8051; diferencias de firmware identificadas. Contraste físico pendiente. [Causa ADPCM](adpcm-cause.md), [streams](streams.md). |
| OPL2 y CMS | OPL externo existente, timers/estado y cadencia racional; dos SAA1099, tonos, ruido, doce voces y cambios de registro. Hay una corrección de envolventes aislada; arranque/fase pendientes. [OPL](opl.md), [CMS](cms-complex.md), [envolventes](envelopes.md). |
| Captura | Comparador ideal y ocho decisiones SAR del firmware, 256 códigos, señales variables, bloques DMA de uno/257 bytes, auto-init y presión de DMA. Captura máxima de 65.536 bytes y tiempos físicos no están acreditados por esa batería. [ADC variable](adc-dynamic.md). |
| MIDI y gameport | UART real del MCU, modos MIDI concretos y temporización digital del gameport. Cobertura parcial, sin equivalencia física exhaustiva. [Tarjeta](card.md). |
| Audio económico | Mismas muestras y etiquetas que la referencia, dos MAC de salida y un MAC FIR compartido. Escalas de 4 V y recorte de prueba a 1 V; latencia adicional comprobada. [Producción](production.md). |
| Audio hasta PCM | Rama DSP por eventos, ramas OPL/CMS rápidas, suma, volumen/acoplamiento, FIR y PCM16 a 48/96 kHz; ambas ROM/relojes y controles negativos. [Cadena](audio-chain.md). |
| Respuesta y transitorios | 36 barridos nominales, tonos RTL y señales sintéticas continuas; cambios de volumen, mute, sobrecarga, recorte y retorno. Los errores numéricos no calibran el silicio. [Respuesta](audio-response.md), [transitorios](audio-transients.md). |

## Referencias de investigación

El previo de micrófono con T2 abierto es un **RTL aislado**, no conectado al
MCU. El AGC dispone de ecuaciones y contraste independiente en ngspice; aún
no tiene RTL ni calibración a la tarjeta original. [Micrófono](mic-input.md),
[AGC](agc-spice.md).

La consulta posterior de macromodelos queda en `analog-followup-notes.json`:
el transistor Central se descargó sin modificar, pero no está cualificado;
los intentos con el LM324 TI no superaron las comprobaciones de punto DC/datos
finitos. No se presentan como ensayos aprobados ni bloquean el avance del core.

Los modelos de potencia, amplificador, previo y SPICE sirven para validar
respuestas equivalentes. No son todos componentes obligatorios de ejecución.
Las funciones de la tarjeta se conservan; la implementación se simplifica
con criterios medidos, no suprimiendo efectos relevantes.

## Decisiones confirmadas

- Destinos activos: MiSTer y EP4CE55 con DeMiSTify. SiDi deja de ser objetivo
  por decisión del usuario; MiST tampoco pertenece al alcance activo.
- Placa y ruta de audio se elegirán **independientemente al compilar**.
  MiSTer también podrá seleccionar la ruta detallada o la equivalente.
- El contrato está en `../config/fidelity-scope.json`; `ECONOMY` ya elabora
  una sola ruta en `sb_card_production`. MiSTer tiene preparador de proyecto
  con `--audio equivalent|reference`; ambas variantes están simuladas, sólo la
  económica tiene fitting completo. La composición usa 50 MHz.
- Un único MCU con dos ROM alternativas; prototipo por comandos separado de
  la composición final. Una sola instancia OPL2 y un par CMS interno o externo.
- El XT aporta CPU, memoria, DMA/PIC e infraestructura; cada placa, su backend.
  No duplicar mezcla, filtros o conversión de tasa para la misma función.

La [revisión histórica de composición](xt-target-boundary.md) detectó MCU y
prototipo juntos en `sb_card`. La [composición de producción](production.md)
resuelve esa duplicación por construcción y conecta cargador, MCU y audio.
El XT anfitrión no se ha integrado ni modificado.

## Área: alcance de las cifras

| Composición aislada | Cyclone V | Cyclone IV E |
|---|---:|---:|
| Tarjeta digital de desarrollo | 3.821 ALM estimadas | 9.456 LE |
| Cadena propia de audio | 4.377–4.556 ALM estimadas, 35 DSP | 13.707–14.320 LE, 116 multiplicadores de 9 bits |
| Audio económico a 50 MHz | 4.303 ALM estimadas, 24 DSP | 13.500 LE, 74 multiplicadores de 9 bits |
| Producción: MCU + cargador + audio económico | 6.982 ALM estimadas, 25 DSP | 20.806 LE, 75 multiplicadores de 9 bits |
| Previo lineal experimental | 932–936 ALM estimadas, 22 DSP | 3.346–3.358 LE, 58 multiplicadores de 9 bits |
| Cargador aislado, 4/8 KiB | 87/86 ALM estimadas; 32.768/65.536 bits de RAM | 182/185 LE; 32.768/65.536 bits de RAM |

Mapas identificados en `card-validation.json`, `audio-chain-validation.json`
y `mic-input-validation.json`. Son Analysis & Synthesis, **sin fitting, Fmax
ni prueba de placa**. La cadena excluye motores MCU/OPL/CMS, ROM, ISA y XT;
el previo tampoco incluye AGC. No se suman como si fueran un sistema final.
El Cyclone IV medido es EP4CE55, coincidente con la familia/capacidad del
destino DeMiSTify. La revisión de placa y su pinout siguen por seleccionar;
la coincidencia del dispositivo no acredita fitting ni temporización.
La producción incluye 12 KiB lógicos de RAM (8 KiB de firmware cargable y
4 KiB del FIR); excluye motores OPL/CMS, XT y backend. El mapa de
[producción](production-validation.json) confirma un JT8051 y una ruta de audio.
El ahorro inicial no acredita encaje en EP4CE55 con el XT.
El cargador aislado usa 83 registros y ningún multiplicador; su
[informe propio](firmware-store-validation.json) distingue modelo portable,
modelo Intel y pruebas con las ROM locales.

## Integración MiSTer medida

El conjunto usa **33.452 ALM (80 %), 496 bloques RAM (90 %), 85 DSP (76 %)**. La jerarquía confirma un JT8051, un OPL2,
dos SAA1099 y los 8237/8259 originales. CPU de 10 MHz y modo 8080 conservados.
El build estable original permanece intacto por sus hashes.

Cierre de rutas restringidas: setup +0.059 ns / hold +0.241 ns / recovery +4.006 ns / removal +0.695 ns / minimum pulse width +0.370 ns.
El audio a 50 MHz tiene +2,975 ns de setup; el mínimo global de +0,059 ns
corresponde a HDMI y es estrecho. La revisión conserva 4 entradas y 50 salidas
de plataforma sin restricción completa;
no se presenta como una validación física de todas las E/S.
La [auditoría de E/S](mister-io-audit.md) confirma que el inventario es idéntico
al de la base anterior y distingue HDMI, audio, HPS y los pines compartidos.
La carga DSP usa la SD del HPS; no requiere activar el SPI secundario del core.
La tarjeta entrega PCM al backend existente. HDMI, su PLL reconfigurable y
el enlace físico pertenecen a MiSTer. La revisión general de esas interfaces
se sigue por separado de la integración del periférico.

El cálculo segmentado mantiene cero diferencias en fuentes y PCM frente a
la referencia sin modificar. Pasan 11.078 tramas estéreo, ambas ROM,
DMA con el 8237 real, reset, el calendario del MCU y controles negativos.
[Explicación](audio-timing.md) · [Evidencia actual](mister-timing-validation.json).
El recibo del primer fitting, que no cumplía la temporización, no se distribuye.

## Próximos pasos, por orden

Está preparado [SBPROBE para DOS](dos-probe.md): reset, versión y eco completo
con un binario 8086 de 786 bytes. Pasa 1.024 ecos y seis controles negativos
en un ejecutor x86 conectado al MCU real en RTL con ambas ROM. El ejecutor
usa una consola DOS mínima; no se presenta como un arranque DOS ni prueba de placa.

1. Ejecutar el [protocolo DOS y de placa](mister-board-validation.md): carga física SD,
   detección, PCM/DMA/IRQ, FM, CMS, volúmenes independientes y estabilidad
   de discos tras reset. La escucha comunicada por el propietario cubre los
   tres modos de audio; no marca como pasadas las 14 pruebas formales.
2. Preparar el adaptador EP4CE55/DeMiSTify y medir su presupuesto completo.
3. Conectar transportes de captura, MIDI y gameport y ampliar arranque CMS.

El cierre general de E/S y los modos de reloj HDMI son trabajo del backend
de plataforma. El ensayo opcional está separado en una rama local
de temporización de la plataforma MiSTer, commit `2935cc3`; su fitting a 165 MHz queda
con temporización abierta y no sustituye el build de tarjeta aquí cualificado.

Los [resultados de producción](production-validation.json) identifican las
fuentes y separan estimaciones de audio, tarjeta y destinos. Los informes de
hitos anteriores siguen describiendo sus revisiones históricas.

## Git y evidencia

Se versionan fuentes, contratos, documentación y resúmenes con hashes.
Las trazas crudas, informes de entrega, dependencias y herramientas permanecen
locales e ignorados. [Uso y evidencias](usage.md) explica qué puede repetirse
con un clon limpio y qué necesita material adicional.

Los documentos técnicos anteriores describen hitos concretos; sus listas de
pendientes no sustituyen este estado consolidado. La portada acumulativa
anterior se conserva en [el registro histórico](history/development-log-2026-10-20.md).
