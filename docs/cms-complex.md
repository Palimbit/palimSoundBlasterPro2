# CMS rápido: ruido, dos chips y registros en marcha

20 de octubre de 2026. Esta ampliación prueba la rama rápida existente con
dos SAA1099 sin modificar. Añade banco y herramientas de prueba; **no cambia
el RTL de la tarjeta, del filtro ni del núcleo CMS**. Por tanto se conservan
las síntesis identificadas en `cms-prefilter-validation.json`, sin una nueva
estimación de ocupación ni afirmación de fitting.

## Fuente y escala

Se observan las cuatro salidas públicas del par CMS. Cada una conserva el
formato del wrapper: entero no negativo, múltiplo de 64, de 0 a 16.320. Se
suman los dos chips por canal **antes** de la red RC que comparten. En el banco,
el máximo público de un chip corresponde a −1 V equivalente; ambos chips
pueden sumar −2 V. La conversión Q28 usa cociente/resto y redondeo al más cercano.

Esta es una escala común de ensayo, no una calibración física. Difiere del
experimento anterior que normalizaba una sola voz activa a −1 V. No deben
compararse directamente sus cifras dB sin convertir las referencias.

El banco registra todos los cambios de cualquiera de las cuatro salidas,
aunque su suma permanezca igual. El comparador verifica la suma y la separación
izquierda/derecha desde esos valores crudos. Las escrituras se realizan en el
par CMS, sin CPU ni adaptador ISA; sus pruebas de bus siguen siendo evidencia
separada. No se usa firmware ni se modifica OlivettiPCS86.

## Diez escenarios por recorrido

| Etapa | Estímulo |
|---|---|
| 0 | Una voz en el chip 0 sólo a la izquierda; derecha debe permanecer silenciosa. |
| 1 | Seis voces programadas por chip, con frecuencias, octavas y volúmenes estéreo distintos. |
| 2–5 | Los cuatro modos de reloj de ruido, un chip con ruido centrado y el otro silenciado. |
| 6 | Ambos chips con tono y ruido combinados en sus seis voces. |
| 7 | 128 grupos de siete escrituras: volumen, frecuencia, octava, puertas de tono/ruido, reloj de ruido y mute. |
| 8 | Mute de ambos chips sin reiniciar el filtro: conservar y disipar la carga RC. |
| 9 | Reanudación de ambos chips tras el mute. |

Se ejecuta la matriz 50/28,125 MHz por 192/384 kHz de salida. Se conserva una
sola época de fase y estados durante cada recorrido, también entre escrituras,
cambios de modo y mute. La prueba exige actividad del ruido, uso de ambos
chips y canales, programación de las doce voces y 896 escrituras en la etapa
dinámica. El número total de muestras varía ligeramente según el tiempo de
configuración expresado en ciclos; las marcas permiten reconstruirlo.

Las envolventes están desactivadas. Esta batería no modifica ni revalida su
variante de corrección o sus transitorios de arranque, documentados aparte
en `envelopes.md`. Los cuatro modos de ruido se ejercitan con el modelo fijado;
no se introduce aquí un oráculo independiente del polinomio/ruido de silicio.

## Comprobaciones

Cada media rápida se compara exactamente con la integración de las duraciones
entre cambios públicos. Se comprueban los seis estados con una recurrencia
entera separada del controlador RTL, los coeficientes de duración real, la
fase de reducción, la latencia de 25 ciclos y ausencia de overrun/recorte.
También se compara la cuantización con el mismo modelo de entradas promediadas
en coma flotante.

Además, una referencia continua resuelve la red de tres estados al dividir
el tiempo en cada cambio de fuente observado y en cada frontera de salida.
Se compara por separado cada canal y se publican máximo y RMS temporales.
Esta referencia sigue las señales del núcleo, no sustituye esas señales por
un SAA1099 físico supuesto ni comprueba su fidelidad musical de origen.

En mute se exige una cola inicial no nula y una caída posterior hasta el
residuo de cuantización (menos de 128 unidades Q28 en las últimas 32 salidas).
No se exige cero matemático de una recurrencia cuantizada. Reanudar debe
recuperar actividad. Los estados del filtro no se borran al escribir registros.

Se calcula, por etapa y canal, un **RMS del error en los bins FFT entre 20 Hz
y 18 kHz**, con ventana Hann y normalización de energía. Se descartan sólo
las primeras 64 salidas de cada etapa para esta estimación; todas se incluyen
en la comparación aritmética y en el máximo temporal. La etapa de registros
mantiene sus cambios internos dentro de la estimación, sin reiniciar por grupo.

No se resta la media antes de aplicar Hann. La estimación incluye la fuga
espectral de la continua y los transitorios; no separa perfectamente sus
componentes de una banda física. Esto es especialmente relevante en mute.

La resolución es `Fsalida / Nmuestras`, se registra para cada etapa y no
resuelve necesariamente el extremo de 20 Hz: por ejemplo las etapas de ruido
de unos 2.048 puntos tienen espaciado del orden de 97–194 Hz. **No es una cota
de todo el espectro, una medida dBFS, un SNR ni un suelo de ruido físico.** Los
dB usan como referencia el módulo de la ganancia continua de la rama por un
recorrido equivalente de 1 V de un chip completo. Se conservan también RMS
de señal y error en voltios para que esa normalización sea explícita.

## Controles y alcance

Los negativos deben detectar mezclar izquierda en derecha, reiniciar la rama
durante escrituras de registros y corromper una unidad Q28 de una salida de
la traza. El último prueba el comparador sin otra simulación RTL. Se repite
la regresión original con sus propios controles negativos.

La evidencia está en `cms-complex-validation.json` y `cms-complex-evidence/`.
Los hashes fijan fuentes antes de compilar y trazas después de simular. La
ocupación anterior sigue correspondiendo a la rama aislada: 925–940 ALM y
6 DSP en Cyclone V, 2.831–2.866 LE y 16 elementos multiplicadores de 9 bits
en Cyclone IV, sin RAM. No se suman esos recursos a una tarjeta que incluya
parte de la misma red ni se atribuye área a este banco de pruebas.

```powershell
python -X utf8 tools/qualify_cms_complex.py --output build/cms-complex-recheck --negative-controls
python -X utf8 tools/simulate.py --output build/hdl-cms-complex-recheck --negative-controls
```

Las carpetas deben ser nuevas y requieren las dependencias locales ya
identificadas de CMS y herramientas. El banco compuesto es GPL-3.0-or-later;
las herramientas nuevas son MIT. Núcleo CMS y firmware no se distribuyen.

El siguiente trabajo local es tratar la temporización de OPL2 y alinear sus
contribuciones con CMS y DSP para una composición de audio comprobable. Sigue
abierta la calibración de amplitudes, la referencia de silicio CMS/ruido,
envolventes de arranque y la validación física de la tarjeta. No hay integración
de máquina, programación de placa, fitting ni cierre de temporización aquí.
