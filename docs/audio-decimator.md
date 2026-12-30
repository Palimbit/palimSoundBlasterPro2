# Reducción de tasa con antialias

19 de octubre de 2026. `rtl/analog/sb_audio_decimator.sv` es un bloque propio
MIT, opcional y aislado. Conserva tensiones Q28 y prepara la exportación desde
192/384 kHz hacia 48/96 kHz mediante divisores enteros. No reproduce una etapa
analógica original, no sustituye sus filtros y no convierte todavía las tasas
nativas de OPL2 o CMS. La política de simplificación equivalente sigue vigente.

## Tasas y especificación

| Entrada | Salida | División D | Coeficientes | Retardo de grupo |
|---:|---:|---:|---:|---:|
| 192 kHz | 48 kHz | 4 | 193 | 0,5 ms |
| 192 kHz | 96 kHz | 2 | 97 | 0,25 ms |
| 384 kHz | 48 kHz | 8 | 385 | 0,5 ms |
| 384 kHz | 96 kHz | 4 | 193 | 0,25 ms |

El filtro FIR simétrico usa `48·D+1` coeficientes propios calculados con sinc
y ventana Kaiser de β=8,6. La formulación de la ventana está descrita en la
[documentación de SciPy](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.windows.kaiser.html);
no se ha copiado su implementación ni se necesita SciPy. El generador usa
una serie propia para I0 y funciones de la biblioteca estándar.

Se fija banda de paso hasta `0,375·Fsalida`, transición hasta `0,5·Fsalida`
y rechazo objetivo mayor de 80 dB a partir de ahí. Para 48 kHz significa
0–18 kHz de paso y rechazo desde 24 kHz; 18–24 kHz es transición, sin promesa
de banda plana hasta 20 kHz. Para 96 kHz son 0–36 kHz y rechazo desde 48 kHz.
Se centra la sinc en `0,4375·Fsalida`.

Los coeficientes Q30 conservan simetría y su suma se corrige en el término
central para que sea exactamente 2³⁰. La ganancia DC es uno. La FFT de 262.144
puntos de los coeficientes cuantizados da variación de paso menor de 0,001 dB
y rechazo mínimo mayor de 87 dB en los tres divisores. Es una caracterización
numérica en esa rejilla; no es una medición física ni una garantía de un filtro
analógico. `audio_decimator_model.py` genera tablas y resultados verificables.

## Ecuación y fase

```text
y[k] = suma h[j] · x[k·D + D − 1 − j], j=0…48·D
x[n] = 0 para el historial anterior al reset
```

Se produce una muestra por cada D entradas aceptadas. La primera corresponde
a la entrada D−1; no se omite el arranque ni se espera a llenar todo el FIR.
La salida contiene su transitorio causal con historial inicial nulo.
El retardo de grupo de la tabla se debe a la respuesta FIR. El cálculo añade
`Ncoeficientes+1` ciclos del reloj de sistema desde la entrada que dispara cada
resultado hasta `valid`. No es un remuestreador asíncrono ni racional general.

## Unidades, aritmética y caudal

Entrada y salida: dos tensiones incrementales Q28 de 32 bits, rango de −8 a
casi +8 V. El filtro se sitúa antes de la cuantización final a PCM16 para
conservar precisión. No elimina continua, corrige polarización o calibra
amplitudes; esas decisiones pertenecen a la cadena de audio elegida.

Se reutilizan dos multiplicadores, uno por canal, y un coeficiente común en
cada ciclo. Acumuladores de 72 bits, coeficientes Q30, un único redondeo por
salida al más cercano con empates alejados de cero y saturación de rango.
El FIR puede sobrepasar los extremos de una entrada escalón por su respuesta
transitoria. `clip_left` y `clip_right` señalan saturación numérica del último
resultado, sin simular recorte analógico. `clipped` es su combinación.

`sample_enable` solicita una muestra cuando `ready=1`. Una solicitud denegada
no escribe historial ni avanza fase y activa `overrun`, persistente hasta
reset o deshabilitación. El productor debe respetar `ready` y no dar por
aceptada una solicitud con `ready=0`. Mientras se calcula una salida se pueden
aceptar entradas posteriores; sólo se bloquea el siguiente cierre de grupo
si aún sigue ocupado. No hay backpressure de salida: el consumidor debe
atender cada pulso `valid`. Los datos se mantienen entre pulsos.

Con los relojes probados de 50 y 28,125 MHz, el caso más exigente hacia 96 kHz
dispone de al menos 292 ciclos por salida frente a 194 necesarios; hacia
48 kHz dispone de al menos 585 frente a 386. Se comprueba que no hay stall ni
overrun en las cadencias nominales. Todo usa un solo reloj; CDC queda fuera.

## RAM y reset

Cada canal usa historial circular de 128, 256 o 512 palabras de 32 bits.
Se captura el puntero del grupo que dispara el FIR; las entradas siguientes
no cambian ese puntero. La profundidad P cumple `P >= Ncoeficientes + D`.
Antes de acabar el trabajo se aceptan como máximo D−1 entradas adicionales;
por tanto ninguna puede sobrescribir un dato de la instantánea utilizada.
La simulación comprueba direcciones distintas en cada lectura/escritura
simultánea, además de la pertenencia del dato consumido al reset actual.

No se intenta borrar físicamente la RAM con un bucle de reset. Un contador de
muestras válidas enmascara como cero todo historial anterior al reset. Se prueba
el reset con RAM ya cargada de datos no nulos y la cancelación por reset o
deshabilitación. La RAM del MCU y su política de IRAM no se modifican.

Se inspeccionan las seis inferencias de síntesis (tres divisores por dos
familias): dos memorias `altsyncram` Simple Dual Port, 32 bits, dirección y
control de lectura registrados, salida sin registro adicional, sin archivo
de inicialización ni aviso 276027. El modelo mixto de lectura/escritura se
declara DONT_CARE y no se depende de su valor porque no hay colisiones.

`qualify_decimator_ram.py` contrasta la latencia de lectura con el modelo de
Intel instalado, consumido sin copiarlo, en Icarus de cuatro estados. Comprueba
seis combinaciones de familia/profundidad con 5.461 lecturas por combinación.
El negativo que añade un registro de salida debe fallar. El modelo Intel de
Cyclone IV avisa que asume OLD_DATA para el caso mixto; ese caso no se usa.
Es una comprobación de contrato de RAM y configuración inferida, no simulación
post-map de todo el periférico, fitting ni validación de temporización.

Un intento previo de ejecutar ese modelo de fabricante con Verilator divergió
del banco de referencia; no se usa como oráculo de memoria. El mismo banco
y modelo pasan con Icarus. Se conserva el registro de esa divergencia como
evidencia de compatibilidad del simulador. Las pruebas del RTL propio con
Verilator y las del modelo de Intel con Icarus se identifican por separado.

## Pruebas y reproducción

Ocho recorridos: ambos relojes, ambas entradas y ambas salidas. Cada muestra
de salida se compara exactamente con una convolución entera independiente
del mecanismo de RAM. Se ensayan impulso, continua positiva/negativa, tonos
de paso, tonos que producirían alias, dos canales independientes, entradas
aleatorias, saturación, historial sucio, reset, cancelación y backpressure.
Los tonos se ajustan por mínimos cuadrados y se comparan con una evaluación
compleja separada del FIR.

Tres negativos detectan quitar el filtrado, consumir historial no válido y
adelantar la fase. Se repite la regresión original con sus dos negativos.
La síntesis nueva mide exclusivamente este bloque aislado en Cyclone IV/V
para D=2,4,8; no se suma su coste a otras composiciones sin medir el conjunto.

```powershell
python -X utf8 tools/audio_decimator_model.py
python -X utf8 tools/qualify_audio_decimator.py --output build/decimator-recheck --negative-controls
python -X utf8 tools/synthesize_audio_decimator.py --output build/decimator-area-recheck
python -X utf8 tools/simulate.py --output build/hdl-decimator-recheck --negative-controls
python -X utf8 tools/qualify_decimator_ram.py --output build/decimator-ram-recheck
```

Los nombres de salida deben ser nuevos. La receta de memoria lee los seis
informes de `build/audio-decimator-area`, el modelo Intel instalado y el Icarus
local cuyo paquete y binarios están identificados por hashes. Tras una síntesis
con otro nombre, hay que adaptar la ruta de informes de esa receta.
La evidencia definitiva está en `audio-decimator-validation.json` y
`audio-decimator-evidence/`. No se redistribuyen modelos Intel ni herramientas.

## Lo que sigue pendiente

La conversión de las fuentes nativas (por ejemplo el OPL2 de 3.579.545/72 Hz)
a la rejilla interna de 192/384 kHz, su alineación y las amplitudes físicas
siguen separadas de esta reducción de tasa. También falta comprobar la
composición completa de filtros, acoplamiento, mezcla, decimador y normalizador,
antes de cualquier integración de máquina o backend. No hay prueba de placa,
fitting ni cierre de temporización en esta entrega.
