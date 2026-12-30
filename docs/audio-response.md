# Respuesta global de la cadena de audio

20 de octubre de 2026. Caracterización adicional del RTL de `audio-chain.md`,
sin cambios de implementación. Los resultados corresponden a tensiones de
ingeniería y redes ideales; la calibración física de OPL2/CMS sigue pendiente.

## Qué se compara

`tools/audio_response_model.py` encadena la rama DSP, OPL o CMS, la red común
C42/R4/C36, el potenciómetro nominal de 10 kΩ cargado por C1 y 30 kΩ y el FIR
de exportación. Las ramas ya incluyen su ganancia y polo de mezcla.

La referencia continua se calcula por impedancias independientes. Se contrasta
con las matrices de estado de la cascada; para la propagación por eventos se
comprueban además la solución modal y otra exponencial por Taylor con escalado.
Los hashes y errores obtenidos están en `audio-response-validation.json`.

El barrido tiene 401 frecuencias entre 20 Hz y 18 kHz, tres fuentes, tres
fracciones resistivas no nulas (¼, ½ y 1), dos rejillas de reducción y dos tasas
PCM: 36 curvas y 14.436 puntos. El candidato usa una rejilla **uniforme nominal**
de 1,536 MHz, el promedio exacto de la senoide en cada ventana OPL/CMS y la
interpolación lineal de la red común. La rama DSP sigue la transferencia
continua del DAC ideal antes de esa interpolación. La comparación aplica el
**mismo FIR** a ambas respuestas y elimina su retardo de grupo de 24 muestras
PCM. Así el error informado separa la aproximación de la red del filtro de
exportación elegido; no lo compara con una salida analógica sin ese FIR.

El ajuste cero no tiene transferencia permanente desde la fuente. Conserva
la cola de C1 cuando procede, ya probada en `audio-chain.md`; este barrido no
convierte esa cola transitoria en silencio instantáneo.

## Pruebas de la implementación

`tests/sb_audio_response_tb.sv` usa entradas eléctricas sintéticas y el RTL
entero de la cadena. No necesita firmware ni motores MCU/OPL/CMS. Se prueban:

| Reloj | Rejilla intermedia | Salida PCM |
|---|---|---|
| 50 MHz | 384 kHz | 48 kHz |
| 28,125 MHz | 192 kHz | 48 kHz |
| 50 MHz | 192 kHz | 96 kHz |
| 28,125 MHz | 384 kHz | 96 kHz |

Cada configuración recibe tonos de 750 Hz y 18 kHz por las tres ramas,
con volumen fijo en 1: 24 ensayos de 4.096 muestras útiles. Se descartan las
primeras 128 salidas. El ajuste de seno/coseno incorpora continua y los dos
polos lentos de la red de acoplamiento para separar su arranque. El residuo
queda registrado; no se interpreta automáticamente como distorsión o SNR.

El DAC usa escrituras retenidas a 48 kHz, códigos de 8 bits alrededor de 128
y amplitud 64. Su fasor de entrada integra exactamente cada intervalo de reloj
del periodo racional, con cuantización y retención incluidas. OPL recibe una
senoide de amplitud 0,5 V; CMS izquierdo recibe −0,5 + 0,5·sen V y el derecho
cero. Para estas dos entradas el fasor contempla cuantización Q28 y retención
por reloj. Son escalas de ensayo, no voltajes medidos en los chips originales.

Los tiempos salen de `pcm_source_tag`, que identifica el último extremo fino
que contribuye, descontando las 24 muestras del FIR. La publicación física
posterior de la palabra no es el instante sonoro. Los periodos reales alternan
32/33 o 18/19 ciclos; estos ensayos comprueban el RTL con esa cadencia frente
al modelo nominal. No constituyen un barrido RTL exhaustivo de frecuencia,
ajustes, reloj y formato. Los umbrales se fijan en 0,04 dB y 0,15 grados.

Cada palabra PCM se verifica contra su valor FIR Q28 con redondeo y escala
±4 V; el error máximo permitido es media unidad PCM, 61,03515625 µV de ensayo.
Se comprueban índices, ausencia de clipping/fallos y aislamiento derecho CMS.
Los controles negativos de análisis duplican la ganancia esperada o desplazan
el tiempo una muestra de 48 kHz: deben fallar en la aserción concreta. Son
errores de referencia deliberados, separados de los mutantes RTL de la
regresión original y de los tres controles de composición del hito anterior.

## Diferencia respecto a la referencia continua con una onda rápida

Otros cuatro ensayos inyectan una onda cuadrada sintética de
6.991,298828125 Hz, retenida por reloj, con tramo activo
−44.212.899 / 2²⁸ V. Su amplitud aproxima un nivel de una voz de la interfaz
CMS usada anteriormente, pero **no ejecutan el SAA1099 nativo**. El arranque,
ruido y registros del chip conservan su cobertura y límites anteriores.

La referencia sigue cada transición observada por una cascada continua de
seis estados: tres de CMS y tres de la salida común. Se muestrea en los
extremos reales de la rejilla de 192/384 kHz y se aplica el mismo FIR
cuantizado. Se compara con la salida FIR Q28 del RTL, antes de PCM16.
Cada caso conserva 8.192 muestras útiles después de 128 de arranque.

Se informa el error máximo, RMS y RMS de las componentes entre 20 Hz y 18 kHz
mediante FFT con ventana Hann. La resolución es 5,859375 Hz a 48 kHz y
11,71875 Hz a 96 kHz; sólo incluye esos bins finitos. La referencia de dB es
la amplitud activa de entrada por la ganancia CMS en continua y por la ganancia
de salida común a 1 kHz. **No es dBFS, SNR ni una cota de alias para cualquier
señal.** El criterio de esta diferencia global es inferior a −75 dB.

También se registran las líneas plegadas de los armónicos 25 (rejilla 192)
y 53 (rejilla 384), ajustando los demás armónicos impares resueltos hasta 127
y las colas lentas. Su nivel incluye el contenido de la propia referencia
muestreada, no sólo el exceso del candidato. Las líneas próximas a una unidad
Q28 (3,7253 nV) están cerca del suelo aritmético: no justifican una cifra de
rechazo físico. PCM16 tiene un paso mucho mayor; estas medidas débiles son
anteriores a esa cuantización. El RMS de diferencia incluye aproximación
temporal y error numérico, además de componentes plegadas.

## Reproducción y trazabilidad

```powershell
python -X utf8 tools/qualify_audio_response.py --output build/mi-respuesta
python -X utf8 tools/simulate.py --output build/mi-regresion --negative-controls
python -X utf8 tools/package_audio_response.py
```

Las salidas deben ser nuevas. El empaquetador usa los directorios finales
identificados de esta sesión. Se requiere el entorno Python/NumPy/Matplotlib y
Verilator documentado en el proyecto. El banco nuevo y los modelos propios
son MIT. No se reutiliza código externo adicional ni se copia OPL2.

`audio-response-validation.json` identifica fuentes, herramientas, artefactos,
regresión y síntesis reutilizada. `audio-response-evidence/` conserva trazas,
curvas, registros y entradas. La fuente RTL y las tablas usadas se contrastan
con el hito de composición. La estimación de área se conserva porque no ha
cambiado ningún RTL; sigue sin fitting, Fmax, cierre temporal o prueba de placa.

El paquete de este hito contiene las fuentes y documentos del proyecto y
la evidencia nueva. Para ahorrar espacio no duplica las carpetas de trazas
históricas; éstas permanecen en el proyecto y en sus paquetes anteriores.
Las referencias, firmware, herramientas y productos de compilación se excluyen.

Quedan los transitorios y márgenes globales adicionales, la calibración física,
los casos de periféricos de `project-status.md` y, en fases posteriores, la
integración de máquina y el fitting. Este resultado no certifica una tarjeta
completa ni una plataforma FPGA concreta.
