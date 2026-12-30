# CMS: comprobar el orden entre filtrado y reducción de tasa

20 de octubre de 2026. Este experimento rechaza, bajo el criterio de ingeniería
de esta prueba, adoptar la composición **promedio de niveles → mezclador** como
conversión nativa definitiva. El adaptador y el mezclador siguen pasando sus
referencias aritméticas; el problema observado es el orden de las operaciones,
no una discrepancia de su RTL con esas referencias.

No se modifica RTL, el original CMS, firmware ni otra máquina. El banco nuevo
es una composición local GPL-3.0-or-later para simulación; las herramientas
espectrales son propias MIT. No se distribuyen las dependencias externas.

## Fuente y escala de la prueba

Se usa el SAA1099 fijado en `cms-dependency.json`, sin modificar. Su fórmula
de divisor proporciona, para octava 7 y registro 255, una fundamental de
`7.159.090 / (2·512) = 6.991,298828125 Hz`. El núcleo mantiene un nivel cuadrado
en esta configuración, con una sola voz, ruido y envolvente desactivados.
El banco comprueba su cadencia y que el valor público izquierdo sea 0 o 2688
tras el escalado del wrapper; los otros tres canales permanecen a cero.

**El nivel activo se normaliza a −1 V equivalente sólo para este experimento.**
No se afirma que una voz real produzca esa tensión. Todas las cifras dB se
refieren al módulo de la ganancia continua del mezclador multiplicado por
un recorrido de entrada de una unidad. No son dBFS PCM, dBA ni un suelo de ruido
medido de la tarjeta. La calibración absoluta sigue pendiente.

## Comparación espectral independiente

Para CMS se extrae del modelo continuo la subred de tres estados: condensador
en el nodo de corriente, condensador siguiente y polo del mezclador. Sus polos
y residuos permiten calcular tanto la respuesta continua como la recurrencia
discreta obtenida por retención de orden cero.

```text
Hc(f) = suma r[j] / (i·2π·f − λ[j])
p[j] = exp(λ[j]/F)
w[j] = r[j]·(p[j]−1)/λ[j]
Hd(f) = suma w[j] / (1 − p[j]·exp(−i·2π·f/F))
Ha(f) = sinc(f/F)·exp(−i·π·f/F)
```

`Ha` es el promedio de una ventana que termina en el instante de muestra.
`Hd` corresponde a la salida de estado al final de esa misma ventana. En el
camino candidato, cada armónico de entrada se multiplica por `Ha(f)·Hd(f)`;
la referencia continua lo multiplica por `Hc(f)` **antes** del muestreo.
El factor de un armónico impar h de la onda 0/1 es `2/(π·h)`.

Se contrasta Hc contra la eliminación independiente de impedancias de
`mixer_model.transfer`. Hd se contrasta contra la solución del sistema completo
de siete estados y su matriz ZOH existente. Ambas diferencias absolutas deben
ser menores de 1e−12. Los controles que omiten 2π o sustituyen Hd por Hc deben
fallar: confundir la respuesta continua con la discreta ocultaría el problema.

El barrido recorre las 2.048 combinaciones octava/registro en cada rejilla
(192/384 kHz), con armónicos impares hasta 4095. Se consideran líneas por encima
de Nyquist interno que se pliegan a 20 Hz–18 kHz, la banda de paso declarada
para la salida de 48 kHz. El peor caso encontrado permanece igual al limitar
los armónicos a 1023 o 2047. **Esto no es una cota de todo el espectro infinito,
del ruido CMS, de varios canales simultáneos ni de transitorios de registro.**

El mayor error de línea del barrido es −62,71 dB a 192 kHz y −75,48 dB a
384 kHz, con la normalización anterior. Basta ese contraejemplo para rechazar
un criterio provisional de error de línea inferior a −80 dB. Ese criterio
es una elección de ingeniería para esta evaluación, no una especificación
publicada por Creative ni una afirmación de audibilidad.

Como comparación, filtrar continuamente antes de muestrear da, en las líneas
del barrido, máximos de alias de −84,49 y −109,07 dB respectivamente. Son
resultados del modelo ideal de esa red; no certifican una implementación FPGA
ni demuestran conformidad de ruido, varios chips o todas las condiciones.

## Contraste con el CMS y los bloques RTL existentes

`sb_cms_alias_tb.sv` conecta en una simulación aislada el par CMS, el promedio
y el mezclador. No instancia OPL2, CPU, ROM ni una máquina. La voz de prueba
alimenta sólo el canal CMS izquierdo; DSP, OPL y demás canales son cero.
Se registran cambios de nivel, medias de ventanas y resultados de mezcla.

La referencia Python integra duraciones entre cambios y comprueba cada media
exactamente; después comprueba cada salida del mezclador con su modelo entero
de siete estados. Se comprueban secuencia, silencio de canales ajenos, ausencia
de overrun y recorte y suficiente tiempo para completar las transacciones.

Cada recorrido entrega 16.384 ventanas; se descartan 512 sólo para el ajuste
espectral, no para la comprobación aritmética. El ajuste incluye continua y
64 armónicos impares simultáneamente para reducir la contaminación entre
líneas. Se ensayan ambos relojes (50 y 28,125 MHz) y ambas rejillas internas.

Los armónicos observados son h=25, que pliega 174.782,47 Hz a 17.217,53 Hz
con 192 kHz, y h=53, que pliega 370.538,84 Hz a 13.461,16 Hz con 384 kHz.
Las amplitudes candidatas medidas en RTL rondan −63,4 y −75,7 dB; son amplitudes
de alias, **distintas del error complejo candidato−referencia del barrido**.
Las cifras exactas por reloj se registran en `cms-alias-validation.json`.

Dos negativos adicionales deben detectar una mezcla puenteada y un reloj CMS
de 8 MHz. La regresión original con sus negativos se repite. No cambia ningún
archivo RTL sintetizable: las síntesis anteriores conservan sus hashes y
alcance, y no se presenta una estimación de área de esta composición de prueba.

## Decisión y siguiente trabajo

El promedio se conserva como alternativa aritméticamente válida, pero no se
adopta solo delante del mezclador para el camino de alta fidelidad. La siguiente
alternativa debe resolver la respuesta a las transiciones CMS **antes de perder
su temporización al reducir tasa**, o demostrar otra conversión con un error
acotado. Aumentar sin más de 192 a 384 kHz mejora este caso y sigue sin satisfacer
el criterio elegido. Un FIR de salida posterior no elimina alias ya audibles.

Quedan el tratamiento temporal de esa red, el alineado con OPL2/DSP y la
composición de audio completa. Después: calibración física, ampliación de
periféricos y fase de integración/placa cuando corresponda. El estado consolidado
está en `project-status.md`; los documentos de hitos anteriores son históricos.

```powershell
python -X utf8 tools/qualify_cms_alias.py --output build/cms-alias-recheck --negative-controls
python -X utf8 tools/simulate.py --output build/hdl-cms-alias-recheck --negative-controls
```

Cada carpeta debe ser nueva. Se necesitan las dependencias locales previamente
identificadas de CMS y herramientas, sin firmware. Los resultados definitivos
se guardan en `cms-alias-validation.json` y `cms-alias-evidence/`.
