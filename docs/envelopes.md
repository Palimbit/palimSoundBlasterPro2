# Envolventes CMS: comparación y variante corregida

18 de octubre de 2026. Se conserva intacto el SAA1099 fijado en
`cms-dependency.json`. Una receta separada genera una variante GPL con una
corrección de la envolvente de ataque único. El selector de DSP y JT8051
permanecen intactos; este cambio corresponde a los chips musicales CMS.

## Hallazgo y alcance

La [hoja de datos Philips/Mullard de agosto de 1984](https://sam.speccy.cz/systech/saa-1099_data_sheet.pdf),
páginas 13–15, figura 5g, representa el ataque único con retorno final a cero.
En el núcleo fijado, la tabla `phases` asigna cero al modo 6 y conserva
indefinidamente el máximo al concluir el ataque. Cambiar exclusivamente esa
entrada a uno permite alcanzar la segunda fase, que ya representa el cero.

`tools/prepare_cms_corrected.py` verifica el original y hace una sustitución de
un solo carácter en una copia dentro de `build/`. Conserva los avisos y el
resto de los bytes. `correction.json` identifica el cambio y su procedencia.
El original sigue siendo GPL-2.0-or-later; la variante también. Las
composiciones y el banco de envolventes son GPL-3.0-or-later. No se convierte
el bloque externo en código MIT.

| Fuente | SHA-256 |
|---|---|
| Original fijado | `84a9025e1f9409c7ab9794d577b30244b69700e6861ec1ace49dbef846e1a95d` |
| Variante corregida | `e28b7699d4d31029f07d6ee0d1797f264d0ac2348db0850f192efa5f75f2fd7b` |

La modificación es una inferencia contrastada con documentación primaria y
simulación. No se ha medido un SAA1099 físico para confirmar sus transitorios.

## Matriz comprobada

Se ejecutan 256 configuraciones por reloj: dos chips, dos grupos de
envolvente, ocho formas, dos resoluciones, inversión derecha activada o no,
y reloj interno o externo. Se repite a 50 y 28,125 MHz. Se registran 128 pasos
por configuración y se comparan los pasos 65 a 128: **32.768 comparaciones
estables por variante**. Los primeros 64 pasos quedan fuera del oráculo para
separar el arranque y la transferencia de controles pendientes.

El banco escribe registros a través de `sb_cms_pair`, observa el estado sin
forzarlo y comprueba que el nivel llega a la salida pública, que niveles
iguales producen salidas estéreo iguales y que el otro chip sigue en silencio.
Con tono y ruido desactivados, la salida continua permite observar directamente
la envolvente, según la descripción de la hoja de datos. El reloj interno usa
el generador 1 o 4 y se comprueba su intervalo de 512 pulsos CMS; el externo
avanza mediante escrituras de dirección.

El oráculo Python expresa las formas con fórmulas propias, sin utilizar la
tabla de niveles del HDL. Tras el arranque, los modos son cero, máximo,
decaimiento único finalizado, decaimiento repetido, triángulo único finalizado,
triángulo repetido, ataque único finalizado y ataque repetido. También verifica
la reducción a ocho niveles y la inversión derecha.

El original produce **4.096 discrepancias**, todas en modo 6; la variante
corregida produce **cero**. El original funciona como control negativo real
del fallo detectado. Los otros siete modos coinciden en los pasos comparados.

Esto no valida el momento exacto de arranque, cambios de forma en plena
reproducción, todas las reglas de buffering, amplitud analógica, tiempos del
bus físico, espectro de ruido ni equivalencia completa con el chip.

## Regresión del conjunto

Las nuevas recetas seleccionan la variante en copias generadas de nuestros
ejecutores históricos; no modifican sus archivos ni los resultados anteriores.
Los manifiestos de selección distinguen el original verificado de la fuente
efectivamente compilada. Los valores de `dependency.unmodified` de las recetas
antiguas describen exclusivamente el original; no describen la variante.

Se repiten tonos/ruido CMS, FM con ambas ROM y ambos relojes, captura DMA y
MIDI con ambas ROM a 50 MHz, protocolo ISA y la regresión del prototipo.
Se incluyen seis controles negativos de esas baterías. Las trazas y hashes
nuevos están en `envelopes-validation.json` y `envelopes-evidence/`.

La síntesis incluye la tarjeta digital y el OPL2 externo, sin ROM de programa.
Mantiene los tres bancos de estado en lógica en Cyclone IV y rechaza la
advertencia 276027. Sigue siendo Analysis & Synthesis: no fitting, cierre de
temporización ni prueba física.

## Reproducción local

Se necesitan las dependencias verificadas y herramientas descritas en
`opl.md`, además de las ROM autorizadas exclusivamente para simulación local.
Desde la raíz, usando directorios de salida nuevos:

```text
python tools/prepare_cms_corrected.py --output build/cms-corrected-source
python tools/qualify_envelopes.py --output build/envelopes-original --expect-mismatch
python tools/qualify_envelopes.py --output build/envelopes-corrected --source build/cms-corrected-source/saa1099.sv
python tools/corrected_cms_suite.py cms --output build/cms-corrected-regression --source build/cms-corrected-source/saa1099.sv --negative-controls
python tools/corrected_cms_suite.py opl --output build/cms-corrected-opl --source build/cms-corrected-source/saa1099.sv --creative work/firmware-compare/sbv202.hex --negative-controls
python tools/corrected_cms_suite.py area --output build/cms-corrected-area --source build/cms-corrected-source/saa1099.sv
python tools/simulate.py --output build/hdl-cms-corrected --negative-controls
python tools/characterize_analog.py --output build/analog-stages
python tools/package_envelopes.py
```

Las recetas anteriores siguen seleccionando el original. Para usar la variante
hay que preparar explícitamente esta selección; no se ha instalado en una
máquina ni programado una placa. El paquete entrega la receta del cambio,
las fuentes propias y evidencia; excluye las fuentes CMS/OPL2 externas, ROM,
PDF de terceros, ejecutables y bitstreams.
