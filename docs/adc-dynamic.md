# ADC con señal variable, límites y DMA

20 de octubre de 2026. Nueva cobertura del comparador, firmware y transporte
ISA existentes. No cambia el RTL ni añade el filtro de micrófono o AGC.
Creative 2.02 y Anchor se ejecutan exclusivamente en simulación local, con
JT8051 sin modificar y las mismas ROM privadas identificadas anteriormente.

## Qué se verifica

El modelo actual recibe `adc_sample` de 8 bits y compara instantáneamente
`adc_sample < P1`. El firmware escribe en el DAC los valores de prueba y
consulta P2.5. No hay una retención de entrada durante toda la conversión.
Por eso una señal que varía deprisa puede producir un código distinto de la
entrada tanto al comenzar como al terminar las comparaciones.

El banco registra cada consumo efectivo de P2.5 en el núcleo fijado: `cen`,
lectura de bit hacia MD, dirección de bit A5h y lectura de pines, no del latch.
Se conservan ciclo, entrada y valor del DAC. **No se registran opcodes, ROM,
microcódigo ni desensamblados** en la evidencia distribuible.

Un cálculo independiente empieza con prefijo cero y máscara 128. En cada una
de las ocho decisiones exige que el DAC sea `prefijo | máscara`; acepta ese
bit si la entrada observada es mayor o igual al valor de prueba, y divide
la máscara por dos. El byte publicado por MOVX debe ser el prefijo resultante.
Después se comprueba que la lectura de host o DMA devuelve exactamente ese
byte publicado, en orden. La decisión esperada no usa el bit de comparador
calculado por el DUT ni toma su resultado como referencia numérica.

Las formas triangular y alternada se reconstruyen también desde el reloj
y el inicio del caso, de forma independiente al valor registrado. La primera
avanza un código cada `CLOCK_HZ / 2000000` ciclos enteros y recorre 0→255→0;
la segunda conmuta 0/255 cada `CLOCK_HZ / 700000` ciclos enteros. Estos divisores
no equivalen a frecuencias exactas de 2 MHz o 700 kHz en ambos relojes.

Dos estímulos de realimentación comprueban los límites del comparador:
entrada igual al DAC en cada decisión debe aceptar todos los bits (255),
y entrada una unidad por debajo debe rechazarlos (0). Son estímulos
artificiales deliberados, no señales de micrófono.

## Matriz de pruebas

Se ejecutan ambos firmwares a 50 MHz y 28,125 MHz: cuatro ensayos completos,
con los mismos 13 casos en cada uno.

| Caso | Operación | Muestras leídas por ensayo |
|---|---|---:|
| 0 | ADC directo 20h, permutación de los 256 códigos retenidos | 256 |
| 1 | ADC directo, triangular que cambia durante SAR | 64 |
| 2 | ADC directo, alternancia 0/255 durante SAR | 64 |
| 3 | Igualdad entrada/DAC en cada decisión | 4 |
| 4 | Entrada una unidad por debajo del DAC | 4 |
| 10 | DMA 24h, bloque de 257 bytes con los 256 códigos | 257 |
| 11 | DMA 24h con triangular variable | 64 |
| 12 | DMA auto-init 2Ch, tres bloques de 17 con alternancia | 51 |
| 13 | DMA high-speed 99h con triangular variable | 64 |
| 14 | DMA high-speed auto-init 98h, tres bloques de 17 | 51 |
| 15 | Bloque mínimo DMA 24h de un byte | 1 |
| 16 | Captura con byte pendiente, espera y reset DSP sin conceder DMA | 0 |
| 17 | ADC directo después del reset, código 19 | 1 |

Hay 881 bytes leídos por ensayo: 393 por host y 488 por DMA. Los bloques de
257 bytes cruzan el límite FFh/100h del contador. No se prueba aquí un bloque
completo de 65.536 bytes ni un 8237 real. Las constantes de tiempo usadas son
131 en captura ordinaria y 233 en high-speed; sus nombres de comando no
certifican por sí solos la tasa física resultante.

La presión de DMA retiene algunas peticiones durante aproximadamente 250 µs.
El banco cambia la entrada mientras el byte espera y exige DRQ y dato estables.
La concesión debe ser periférico→memoria, consumir el mailbox de salida y
dejar vacío el mailbox de comandos. Un strobe prolongado debe producir una
sola concesión y conservar el byte de bus hasta terminar. Se comprueba una
IRQ por bloque y su reconocimiento, incluidos los tres bloques auto-init.

## Reset y conversión adelantada

El caso 16 deja un byte 255 pendiente sin conceder DMA. El firmware puede
efectuar las ocho comparaciones del siguiente byte mientras el mailbox
sigue lleno, sin publicarlo aún. La evidencia distingue el byte publicado
del grupo adicional de comparaciones sin publicación. No se atribuye a la
tarjeta una FIFO adicional ni un número de muestras entregadas que no se leyó.

El reset de puerto DSP debe cancelar DRQ, IRQ y los datos pendientes y mantener
el perfil de firmware seleccionado. El caso posterior debe devolver 19,
sin filtrar el 255 anterior. No se cambia ni se vuelve a demostrar aquí toda
la retención de IRAM caliente, ya cubierta por `profiles.md`.

## Controles negativos y límites

Se compilan dos copias locales mutadas, conservando las fuentes originales:

- Comparador `<=` en lugar de `<`: debe fallar el caso de igualdad.
- DMA de captura inyectando indebidamente un comando al DSP: debe fallar la
  comprobación del mailbox tras la primera concesión.

Otro control de análisis supone erróneamente que toda la conversión retiene
el valor de la primera comparación; debe fallar con una entrada variable.
La regresión original se repite con sus dos mutantes RTL. Estos controles no
son cambios de la implementación entregada.

El cálculo independiente comprueba la conducta SAR ideal y el transporte.
No es una segunda CPU 8051 ni un oráculo de silicio: la secuencia de instantes
de lectura procede del JT8051 fijado. Se registran los intervalos entre primera
y última comparación por caso, sin presentarlos como tiempos medidos del chip.
Tampoco se certifican retardos del comparador, establecimiento del DAC,
metastabilidad, ruido, impedancias, filtros de entrada, AGC o captura simultánea
con reproducción. Esos límites conservan su importancia para la fidelidad.

## Reproducción y trazabilidad

```powershell
python -X utf8 tools/qualify_adc_dynamic.py --output build/mi-adc --negative-controls
$env:MAKEFILES=(Resolve-Path tools/low_disk_make.mk).Path.Replace('\','/')
python -X utf8 tools/simulate.py --output build/mi-regresion-adc --negative-controls
Remove-Item Env:MAKEFILES
python -X utf8 tools/package_adc_dynamic.py
```

Las carpetas de salida deben ser nuevas. El runner ADC selecciona la regla
sin cachés PCH para reducir espacio temporal. Se requieren las dependencias
JT8051 y ROM locales ya preparadas; no descarga firmware. El empaquetador usa
los directorios finales de esta sesión y verifica cada fuente y traza.

El banco compuesto es GPL-3.0-or-later; la herramienta de análisis propia es
MIT. `adc-dynamic-validation.json` identifica hashes de fuentes, herramientas,
ROM privadas, controles y regresión. `adc-dynamic-evidence/` contiene sólo
las trazas y registros permitidos. No se distribuyen ROM, microcódigo, núcleos
de referencia, herramientas, ejecutables ni productos de programación de FPGA.

Se contrastan las fuentes de producción con los mapas anteriores de
`sb_card_isa`: no hay nueva síntesis ni nuevo consumo por estas pruebas. Esos
mapas no incluyen ROM externa, OPL2, la nueva cadena analógica o una máquina;
no se suman a otras estimaciones como si fueran un fitting conjunto.

El siguiente bloque pendiente de implementación es la entrada de micrófono:
investigar su red y AGC y fijar cómo alimentar esta interfaz en una FPGA.
Quedan también más casos de periféricos y, después, integración de máquina,
fitting y contraste físico. Este hito amplía la validación del ADC existente.
