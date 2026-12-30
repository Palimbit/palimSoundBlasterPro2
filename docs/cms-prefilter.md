# Rama CMS rápida antes de reducir tasa

20 de octubre de 2026. Nueva alternativa propia MIT, `sb_cms_prefilter.sv`,
aislada de las composiciones anteriores. Conserva la subred CMS a 1.536.000
ventanas/s y selecciona su resultado filtrado a 192/384 kHz. Corrige el orden
que falló en `cms-alias.md` en los casos ahora ensayados. No certifica todavía
ruido, todas las voces, transitorios de registro ni la tarjeta completa.

## Qué representa y dónde se conecta

La entrada estéreo sigue siendo `1500 Ω × corriente total inyectada`, en
voltios incrementales Q28 de 32 bits. La corriente sumidero tiene signo negativo.
No es PCM16 de los sintetizadores ni una conversión calibrada de su amplitud.

Se extraen los estados [1,2,5] de la red lineal del mezclador para cada canal:
el nodo CMS con 1 nF, el siguiente con 2,2 nF y el polo de realimentación del
mezclador con 1 nF. Se preservan sus acoplamientos, cargas y ganancia. Las
salidas son **contribuciones CMS ya filtradas al resultado de mezcla**. No deben
alimentarse a la entrada CMS del mezclador completo: duplicaría la red y su
ganancia. La futura composición deberá sumar estas contribuciones con las
ramas DSP/OPL equivalentes y aplicar una política común de rango y controles.

La separación es válida para el modelo lineal ideal usado aquí, por
superposición. No demuestra saturación analógica, comportamiento del NJM3403A
real ni una escala absoluta del SAA1099. El modelo de la tarjeta digital y
las referencias originales permanecen intactos.

## Cadencia y cálculo

`sb_audio_fast_aperture.sv` es una variante propia separada del promedio anterior.
Integra todos los niveles retenidos por intervalos del reloj. La fase racional
cierra ventanas a `ceil(n·CLOCK_HZ/1536000)`. Dos divisores restauradores calculan
tres bits por ciclo, con un último ciclo parcial cuando procede. El redondeo
es al más cercano con empates alejados de cero; la media no sale del rango
de sus entradas. Para los relojes admitidos necesita 13 ciclos tras el cierre.

La fuente registrada en un flanco se observa durante el intervalo siguiente.
No se utiliza `pcm_valid` de OPL2 para muestrear CMS. El modelo resuelve las
variaciones del núcleo a resolución del reloj; no interpola flancos subciclo.

La duración real de cada ventana rápida es 32/33 ciclos a 50 MHz o 18/19 a
28,125 MHz. Para cada duración se genera por separado la transición ZOH exacta
del circuito de tres estados, `E=exp(A·Δt)` y `G=integral exp(A·t)·B dt`.
No se supone que todas las ventanas duren el período medio. Los coeficientes
son Q30 y los estados Q28. La cuantización y la aproximación temporal de la
entrada son errores distintos y se publican por separado.

Dos multiplicadores 32×32, uno por canal, recorren diez productos de la matriz
dispersa. Los acumuladores son de 68 bits; cada estado se redondea una vez y se
limita al rango firmado. La captura y el commit necesitan 12 flancos en total,
con margen frente a los 18 ciclos mínimos entre ventanas rápidas. Los estados
se actualizan juntos; no se consumen estados parcialmente actualizados.

La salida se publica cada cuatro u ocho ventanas rápidas, **después de filtrar**.
Sus instantes corresponden exactamente al subconjunto de la fase rápida que
coincide con la rejilla de 384/192 kHz. `valid` llega 25 ciclos después de la
frontera de esa muestra: 13 del promedio, uno de transferencia y 11 desde la
captura hasta el commit del filtro. Ese retardo de cálculo es adicional a la
dinámica propia de la red. Las salidas se mantienen entre pulsos.

No hay backpressure de entrada o salida; el llamador entrega niveles retenidos
síncronos y consume cada `valid`. `overrun` persiste hasta reset/deshabilitación.
`clipped` acumula el recorte numérico de los trabajos rápidos del grupo publicado.
La prueba nominal y los extremos de entrada no provocan recorte. Reset o
deshabilitación cancelan los trabajos y borran estados/fase/salidas. No se
modifica la política de IRAM ni el reset por puerto DSP, y no hay conexión de
este reset a una máquina todavía.

## Verificación de aritmética y circuito

Se comparan exactamente todas las medias con una integración entera de duraciones
entre cambios y los seis estados con una recurrencia entera independiente del
controlador RTL. La matriz se contrasta también contra una solución modal con
autovalores, distinta de la exponencial usada para generarla. Dos controles
rechazan sustituir la duración real por la nominal u omitir un acoplamiento.

Cuatro recorridos nativos emplean el CMS fijado, sin modificar, con una voz en
octava 7/registro 255, ambos relojes y ambas salidas. Como en el experimento
anterior, el nivel activo se normaliza a −1 V equivalente para analizar el orden
de procesado; **no es una medición de la amplitud de una voz real**. Dos recorridos
sintéticos adicionales ejercitan canales independientes, continua, eventos
irregulares, valores extremos, pulsos rápidos y cancelación de trabajos activos
por reset y deshabilitación.

En total son 70.656 salidas y 413.696 ventanas rápidas estéreo. Los tres negativos
RTL deben detectar tomar una instantánea en vez de la media, usar los coeficientes
de duración corta siempre o publicar con una fase adelantada. Se repite también
la regresión original con sus negativos. Resultados y hashes identifican las
fuentes anteriores a cada compilación y las trazas completas.

## Resultado de alias y límites

La línea antes observada alrededor de −63,4 dB con 192 kHz baja a unos −84,9 dB;
la de −75,7 dB con 384 kHz baja a aproximadamente −110 dB. Los valores exactos
varían ligeramente con la cuantización de flancos al reloj y están en el JSON.
Ambas cumplen el criterio provisional de −80 dB para **ese caso de tono**.

Son dB respecto a `|ganancia continua de la rama| × recorrido de entrada de
una unidad`, no dBFS PCM ni un ruido físico medido. El ajuste descarta 512
ventanas de arranque sólo para el espectro, mientras que la comparación
aritmética incluye todas. La cuantización de estados se compara con el mismo
modelo flotante de entradas promediadas; el contraste temporal adicional sigue
cada transición observada mediante la red continua.

Con la fuente nativa de prueba, la diferencia temporal con esa referencia
continua tiene un pico de unos 33 µV y RMS de unos 6,6 µV en la escala normalizada.
**No se atribuyen esas cifras a error de la tarjeta física.** Tampoco se afirma
un error instantáneo inferior a −80 dB: ese criterio se aplica a las líneas
de alias examinadas.

El barrido numérico nominal de las 2.048 combinaciones de tono por cada salida,
con armónicos impares hasta 4095, da un error máximo de línea respecto al circuito
continuo de unos −100,07 dB en 20 Hz–18 kHz. Se obtiene el mismo peor caso al
limitar a 1023 o 2047 armónicos. Es un barrido finito, con rejilla rápida uniforme;
no una cota del espectro infinito, del ruido, de todos los transitorios o de los
efectos del reloj. Los cuatro recorridos RTL sí incluyen sus intervalos reales.

La rama no elimina todo alias: conserva la atenuación natural de la red y
reduce mucho el error introducido por procesarla demasiado tarde. Aún faltan
ruido, varias voces/chips y estímulos de registro antes de aceptar el camino
completo. OPL2 y DSP requieren su tratamiento temporal y alineación separados.

## Reproducción y área

```powershell
python -X utf8 tools/cms_prefilter_model.py
python -X utf8 tools/qualify_cms_prefilter.py --output build/cms-prefilter-recheck --negative-controls
python -X utf8 tools/characterize_cms_prefilter.py --output build/cms-prefilter-characterization-recheck
python -X utf8 tools/synthesize_cms_prefilter.py --output build/cms-prefilter-area-recheck
python -X utf8 tools/simulate.py --output build/hdl-cms-prefilter-recheck --negative-controls
```

Las carpetas deben ser nuevas; se requieren las dependencias locales identificadas
de CMS y herramientas. No se necesita firmware. La síntesis nueva incluye el
promedio rápido y la rama estéreo, pero no el sintetizador, otras ramas ni la
tarjeta. No tiene RAM de historial. Las cifras son Analysis & Synthesis, sin
fitting, temporización cerrada ni placa. El total integrado no se obtiene
sumándolas a otra composición que ya incluya parte de la misma red.

La evidencia definitiva se registra en `cms-prefilter-validation.json` y
`cms-prefilter-evidence/`. Se mantienen las licencias separadas: RTL propio MIT,
banco con CMS GPL-3.0-or-later, núcleo CMS GPL-2.0-or-later fuera del paquete.

La batería definitiva usa `build/cms-prefilter-final`. El intento anterior
`cms-prefilter-qualified` se detuvo porque el negativo de duración se detectó
en su metadato antes que en los estados, mientras el runner esperaba el segundo
mensaje. Se corrigió la expectativa del runner y se repitió toda la batería;
no se cambió el RTL para ese ajuste. El intento incompleto no cuenta como
calificación aprobada.
