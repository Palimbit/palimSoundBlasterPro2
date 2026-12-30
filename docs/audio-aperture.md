# Adaptación temporal de niveles retenidos

19 de octubre de 2026. `rtl/analog/sb_audio_aperture.sv`, propio MIT, es una
opción aislada para transferir niveles retenidos a 192/384 kHz internos.
Integra todos los intervalos del reloj de sistema, incluidos pulsos que no
coinciden con un instante de muestreo de salida. No se incorpora a la tarjeta
ni se elige todavía como conversor definitivo de alta fidelidad.

## Por qué no basta el pulso de OPL2

La auditoría `tools/audit_source_timing.py` identifica por hash las fuentes
existentes sin copiarlas ni alterarlas. El OPL externo mantiene PCM16 entre
resultados y usa una tasa media exacta de 3.579.545/72 Hz. Su `pcm_valid`
coincide con la condición que registra el siguiente nivel; un consumidor
síncrono observa el nivel nuevo en el intervalo siguiente. No debe usarse
ese pulso como puerta de muestreo de CMS.

El par CMS usa habilitaciones racionales a 7.159.090 Hz. En el núcleo fijado,
el mezclador registra su salida con `ced`, un ciclo después de `ce`. La salida
es pública y retenida; no equivale a disponer de las seis corrientes analógicas
individuales. La auditoría establece comportamiento del código, no tiempos
medidos del DAC físico. El original SAA1099 y el contexto OPL permanecen intactos.

## Contrato del nuevo bloque

Entrada: niveles estéreo firmados de 32 bits, en la misma escala antes y
después; por ejemplo tensiones Q28 si ya están justificadas. No convierte
PCM16 a voltios, no fija ganancias CMS/OPL ni elimina continua. La escala
absoluta de esas fuentes sigue abierta.

Todo usa `clk`. El nivel presente en un flanco describe el intervalo de
reloj que acaba de terminar. Un productor registrado en ese mismo flanco
se observa naturalmente en el intervalo siguiente, debido a las asignaciones
no bloqueantes. No hay entrada `source_valid`: se suman los niveles retenidos
en cada intervalo, sin reemplazar silencio por un supuesto punto medio.

Desde el reset, la ventana k termina en el ciclo
`b[k] = ceil((k+1)·CLOCK_HZ/OUTPUT_HZ)`. La primera empieza antes del ciclo 1;
las siguientes empiezan inmediatamente después de la ventana anterior.

```text
A[k] = suma de x[t] para b[k−1] < t <= b[k], con b[−1]=0
N[k] = b[k] − b[k−1]
y[k] = redondeo_simétrico(A[k] / N[k])
```

La fase acumulada conserva la tasa media racional: no hay error acumulativo
por redondear a un período fijo. Cada frontera difiere de su instante ideal
en menos de un ciclo; **no es una interpolación subciclo**. Los períodos son
260/261, 130/131, 146/147 y 73/74 ciclos en las cuatro configuraciones probadas.

Dos sumadores acumulan simultáneamente los canales. Dos divisores binarios
restauradores calculan el cociente mientras se acumula la siguiente ventana.
Se redondea al más cercano con empates alejados de cero. Una media de entradas
firmadas dentro de rango permanece dentro de rango: no hace falta recorte.
La anchura interna `32+ceil(log2(MAX_COUNT))` también cubre el extremo negativo.
No hay multiplicador ni memoria de historial.

`valid` aparece 41/40/40/39 ciclos después del cierre, según configuración;
`window_cycles` se publica con el resultado. Los datos se mantienen entre
pulsos. No hay backpressure: la configuración exige que el divisor termine
antes de la siguiente ventana. Se admiten y validan aquí sólo los cuatro
pares de parámetros indicados, con 50 y 28,125 MHz y 192/384 kHz.

Reset o `enabled=0` cancelan suma y división y dejan salidas a cero. Al volver
a habilitar comienza una nueva época de fase cero. Esto no toca el reset DSP,
la IRAM del MCU ni el selector de perfil de arranque. La composición posterior
deberá definir expresamente qué señal gobierna este reset; aún no está cableada.

## Fidelidad y limitación de alias

Promediar conserva el área de pulsos representados por el núcleo. No convierte
por sí solo una fuente arbitraria en una señal de banda limitada. La apertura
rectangular ideal tiene magnitud `abs(sin(pi·f/F)/(pi·f/F))` y retardo de media
ventana, además del cálculo. Este resultado se deriva de integrar una
exponencial compleja; las ventanas reales alternan longitudes enteras.

| Rejilla interna | Atenuación ideal de la apertura a 18 kHz | A 20 kHz |
|---:|---:|---:|
| 192 kHz | −0,12594 dB | −0,15559 dB |
| 384 kHz | −0,03142 dB | −0,03879 dB |

Son cálculos de esta apertura, **no mediciones RTL de tonos ni respuesta de
la tarjeta física**. La retención propia de la fuente, sus filtros analógicos
y la apertura son efectos distintos. No se ha eliminado la respuesta de
retención del DAC sustituyéndola por interpolación ideal.

El promedio tiene rechazo insuficiente para garantizar por sí solo el alias
de toda la banda CMS al reducirla a la rejilla interna. Por ejemplo, un tono
continuo en `F+1 kHz` conserva aproximadamente −45,7 dB con F=192 kHz y se
plegaría a 1 kHz. El FIR de exportación posterior no puede eliminar un alias
que ya está dentro de la banda audible. La cifra exacta de ese ejemplo es
analítica, no una prueba de salida del núcleo CMS.

Por tanto **no se declara cerrada la conversión nativa de alta fidelidad**.
Falta cuantificar el alias con las fuentes y sus redes analógicas, y contrastar
un tratamiento de las transiciones antes de reducir la tasa interna. 384 kHz
reduce el error de apertura, pero no constituye por sí solo esa demostración.

## Validación

Cuatro recorridos con 3.840 ventanas cada uno. Estímulos propios, no capturas
de una tarjeta: silencio, continua ±1 V, niveles sinusoidales retenidos a la
cadencia racional OPL, trenes rápidos a la cadencia CMS, actualizaciones
irregulares, fracciones de medio LSB y extremos firmados. Ambos canales
se ejercitan independientemente.

La referencia integra **duraciones entre eventos de cambio**, con enteros
Python y división cociente/resto. Es independiente de los sumadores por ciclo
y del divisor serial del RTL. Se comprueban todas las salidas, fronteras,
longitudes de ventana y latencia. El error respecto a la media exacta no
supera 0,5 LSB. Se cancelan divisiones activas por reset y por deshabilitación;
512 salidas de silencio por recorrido confirman que no reaparecen datos.

Los negativos sustituyen la media izquierda por una instantánea, truncan el
redondeo o redondean el período a una duración fija. Cada uno debe fallar por
su comprobación específica. La regresión original se ejecuta de nuevo con
sus negativos. La síntesis mide las ocho combinaciones de familia y parámetros,
sin fitting, cierre de temporización ni prueba de placa. No se prueba aún la
composición con los núcleos reales ni la cadena analógica completa.

```powershell
python -X utf8 tools/audit_source_timing.py --output build/timing-recheck
python -X utf8 tools/qualify_audio_aperture.py --output build/aperture-recheck --negative-controls
python -X utf8 tools/synthesize_audio_aperture.py --output build/aperture-area-recheck
python -X utf8 tools/simulate.py --output build/hdl-aperture-recheck --negative-controls
```

Las carpetas de salida deben ser nuevas. La auditoría consume el contexto
OPL instalado identificado en `opl_context.py`, sólo en lectura. Las fuentes
externas y herramientas no se distribuyen. La evidencia definitiva se registra
en `audio-aperture-validation.json` y `audio-aperture-evidence/`.
