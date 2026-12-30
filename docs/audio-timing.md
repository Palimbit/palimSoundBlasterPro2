# Segmentación del audio y reset de MiSTer

[Inicio](../README.md) · [Integración MiSTer](mister-integration.md) · [Producción](production.md)

Esta continuación corrige la ruta aritmética que incumplía el ciclo de 20 ns
en el primer fitting. No cambia los coeficientes, la precisión ni los tiempos
representados de las muestras. La referencia anterior permanece sin modificar
y sirve como oráculo independiente de la nueva planificación.

## Cálculo y fidelidad

`sb_audio_mac_pipeline` registra cuatro etapas: operandos/coeficiente,
producto, acumulación y redondeo/saturación. Conserva productos completos de
32×32 o 40×40 bits, acumuladores de 68/84 bits y redondeo al más próximo con
empates alejándose de cero. La forma algebraica del redondeo negativo evita
encadenar negaciones anchas; se comprueba frente a un oráculo de 128 bits.

Las ramas nuevas se generan en `sb_audio_pipelined_sources.sv` a partir de
los mismos originales identificados por hash. `sb_audio_fine_sources.sv` y
la cadena de referencia conservan sus bytes. La rama DSP emite dos términos
por ciclo para mantener exactamente el calendario anterior de trabajos y su
cola de eventos: una variación del DAC puede coincidir con una frontera de
muestreo. OPL y CMS conservan sus matrices y aperturas de entrada.

Las tres fuentes publican las mismas muestras, indicadores de recorte y
etiquetas, tres ciclos después. El control del potenciómetro se retrasa esos
mismos tres ciclos para conservar la asociación con la muestra original.
El volumen externo de tarjeta y el del PC Speaker siguen siendo independientes.

La red de salida usa dos MAC segmentados y una entrada pendiente, que conserva
los valores, etiqueta y volumen recibidos. Absorbe la variación de separación
entre publicaciones sin perder muestras ni volver a leer un control cambiado.
El FIR conserva coeficientes, memoria, acumuladores de 72 bits y retardo de
grupo. Se registran su producto y la suma final antes del redondeo, añadiendo
dos ciclos de cálculo sin modificar la convolución.

Para 384 kHz → 48 kHz a 50 MHz, la batería mide 402 ciclos de latencia extra
frente a la referencia (8,04 µs), frente a los 393 anteriores. El contrato permite
una espera adicional acotada de hasta una trama de cálculo, sin cambiar el
tiempo representado ni el contenido de las muestras. Es latencia de cálculo,
no un cambio de respuesta del filtro.

## Liberación de reset

`machine_hold` mantiene el reset global mientras se descarga el firmware.
El core ya contiene cadenas de dos registros con afirmación asíncrona y
liberación local síncrona para CPU, caché, RAM y puente de transacciones.
El primer informe medía recovery desde el reloj de servicio hasta el reset
asíncrono de esas cadenas como si fuera una transferencia síncrona de datos.

La restricción nueva afecta exclusivamente a `machine_hold` y a cinco pares:

| Instancia del anfitrión | Registros |
|---|---|
| `fast_lowram_path.route` | `release_sync[1:0]` |
| `cpu_buffer` | `control_release[1:0]` |
| `fast_lowram_path.ram.memory_bridge` | `src_release[1:0]` |
| `crossing` | `src_release[1:0]` |
| `fast_lowram_path.ram` | `release_sync[1:0]` |

Se exceptúa la entrada asíncrona de reset de esos diez registros; las rutas
funcionales posteriores y los datos de los puentes siguen temporizados.
No se declaran falsos todos los caminos entre relojes. El informe de diagnóstico
enumera los registros que realmente existen tras el fitting.

El banco de reset instancia los módulos reales del anfitrión en lectura y
barre 256 fases: comprueba la afirmación inmediata y que las cinco cadenas
no se liberen antes de su segundo flanco local. Un mutante que libera el reset
en un solo flanco debe fallar. La simulación digital no mide metastabilidad física.

## Habilitación del MCU

JT8051 y su RAM funcional sólo se actualizan con `cen`. El acumulador de
12 MHz sobre 50 MHz deja intervalos de cuatro o cinco ciclos, comprobados
con el MCU real en simulación y conservando la aserción original de Jotego.
El núcleo y la RAM no cambian; se conserva el borrado frío y la retención
frente al reset del puerto DSP.

Se aplica un margen conservador de dos ciclos de setup y se restaura la
comprobación de hold original con un ciclo de corrección. Sólo afecta a
caminos entre registros internos del CPU, bytes/q de IRAM y lectura MOVX
que comparten esa habilitación. El contador de fase, la secuencia de borrado,
los mailboxes, el cargador, el audio y las conexiones externas siguen a un ciclo.
Las rutas siguen temporizadas a dos ciclos, con una habilitación comprobada;
las interfaces externas permanecen a un ciclo.

## Resultado del fitting y la temporización

El fitting completo pasa con 33.452 ALM, 85 DSP y 496 bloques RAM. El dominio
de sonido de 50 MHz tiene +2,975 ns de setup. El mínimo global es +0,059 ns
en HDMI; hold +0,241 ns, recovery +4,006 ns y removal +0,695 ns. Quedan
4 entradas y 50 salidas de plataforma sin restricción completa y la prueba
física. La jerarquía mantiene un JT8051, un OPL2, dos CMS y los controladores
DMA/PIC originales.

## Reproducción y evidencia

```powershell
python -X utf8 tools/prepare_audio_fine.py
python -X utf8 tools/qualify_audio_economy.py --output build/audio-timing-local --negative-controls
python -X utf8 tools/qualify_audio_timing.py --stage build/mister-snark-local --output build/timing-oracles-local --negative-controls
```

El primer comando sólo regenera fuentes propias y comprueba sus originales;
no toca JT8051, OPL2, CMS ni firmware. La [guía MiSTer](mister-integration.md)
conserva los pasos para preparar el proyecto, probar ambas ROM, DMA y compilar
la máquina completa. La variante detallada se selecciona con `--audio reference`.

Las pruebas de fidelidad comparan las fuentes antes del FIR y el PCM final
contra la referencia sin modificar. Incluyen impulsos, escalones, PRBS,
mute, cambios de volumen, saturación, recuperación y reinicio. Los controles
negativos comprueban corrupción de muestra, coeficientes, redondeo y reset.

El [recibo de esta continuación](mister-timing-validation.json) identifica
fuentes, oráculos, simulaciones y compilación. El primer fitting no cumplía la
temporización; su recibo no se distribuye. Fitting, cierre temporal y prueba física se informan
por separado. No se ha programado la placa ni publicado firmware o bitstreams.
