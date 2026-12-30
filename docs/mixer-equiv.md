# Mezclador estéreo equivalente

19 de octubre de 2026. `rtl/analog/sb_mixer_equiv.sv` es un bloque propio MIT,
opcional y aislado. Aplica la política de `config/fidelity-scope.json`: conservar
la respuesta relevante con ecuaciones equivalentes, sin modelar cada transistor.
No sustituye `sb_card_audio.sv`, no se conecta todavía a los sintetizadores y
no incluye la etapa de potencia. Las mediciones y fuentes anteriores se conservan.

## Conexiones y alcance

Se leen esquema, BOM, símbolos y PCB del commit fijado de
[Snark Barker](https://github.com/schlae/snark-barker/tree/56ed836bd18a120ae084216a1a2f9f8f1fc77076).
`mixer_reference.py` verifica los 53 archivos inventariados y trece grupos
adicionales de pads. Comprueba los valores de 21 componentes y las identidades
OUTR, pin 4, y OUTL, pin 5, de los dos SAA1099 en el símbolo local.

La rama OPL entra desde el seguidor U11D, antes de R35. R35=2,2 kΩ alimenta
C57=4.700 pF y las dos resistencias de mezcla de 15 kΩ en paralelo hacia masas
virtuales. Por eso su carga resistiva es 7,5 kΩ, no 15 kΩ. El cálculo incluye
esa carga compartida, manteniendo U11D y los mezcladores como amplificadores
ideales. Quedan fuera YM3014B y su conversión de muestras a tensión.

Las salidas del mismo lado de ambos CMS están conectadas antes del filtro.
Se suma su corriente en ese nodo. R32/R33=1,5 kΩ llegan a la referencia de
alimentación, tratada como masa incremental ideal; C63/C78=1.000 pF derivan a
masa. R36/R37=10 kΩ conducen al segundo nodo, con C58/C60=2.200 pF y la
resistencia de mezcla de 47 kΩ. Se conservan los dos estados de cada canal,
sin asumir que el SAA1099 sea una fuente ideal de tensión.

El DSP entra en DIGITAL_OUT, después de su filtro y del mute. Alimenta las
dos resistencias de 27 kΩ. Cada mezclador tiene 10 kΩ en paralelo con 1.000 pF.
El bloque no aplica mute global: el mute del DSP debe actuar en su rama previa,
sin cortar OPL2 o CMS. Tampoco incluye micrófono, ADC ni otras entradas.

## Contrato de unidades

Todas las entradas y salidas son tensiones **incrementales Q28**, con rango de
−8 a casi +8 V y un solo reloj. No representan polarización ni alimentación.

| Puerto | Interpretación |
|---|---|
| `dsp_volts` | Tensión en DIGITAL_OUT, entrada de R22/R25 |
| `opl_volts` | Tensión del seguidor U11D, antes de R35 |
| `cms_left_equiv_volts` | 1.500 Ω por la corriente total inyectada en el nodo OUTL |
| `cms_right_equiv_volts` | 1.500 Ω por la corriente total inyectada en el nodo OUTR |
| `left_volts`, `right_volts` | Salidas de U11B/U11C, antes de C43/C42 |

Para CMS, una corriente extraída del nodo tiene signo negativo. La entrada
equivalente es una representación de Norton/Thevenin usada en las ecuaciones,
no una tensión que deba imponerse físicamente al pin del chip. La corriente
total es la suma de los dos CMS de ese lado; los canales izquierdo y derecho
permanecen separados.

**No se deben conectar directamente los PCM de 16 bits existentes.** Su escala
absoluta respecto a YM3014B y SAA1099 sigue pendiente de calibración documental
y física. El desplazamiento `<<6` actual de CMS es una convención del prototipo,
no una medida eléctrica. Tampoco hay que alimentar `dsp_volts` desde la salida
mezclada del modelo anterior: duplicaría la etapa U11. Su salida de filtro
`filtered_volts` sí corresponde al punto definido aquí, con las mismas unidades.

## Ecuaciones equivalentes

Con `o` para C57, `aL,bL` para C78/C60, `aR,bR` para C63/C58 y `mL,mR`
para las dos salidas del mezclador, hay siete estados. Para cada lado CMS:

```text
o' = [uOPL/2200 − o·(1/2200 + 2/15000)] / 4700p
a' = [uCMS/1500 − a·(1/1500 + 1/10000) + b/10000] / 1000p
b' = [a/10000 − b·(1/10000 + 1/47000)] / 2200p
m' = [−uDSP/27000 − o/15000 − b/47000 − m/10000] / 1000p
```

La prima indica derivada temporal. La respuesta continua se resuelve también
con un divisor de impedancias independiente. Para una entrada constante de
1 V en el contrato indicado, las ganancias nominales hacia cada salida son:

| Entrada | Ganancia continua ideal cargada |
|---|---:|
| DSP | −0,370370 |
| OPL2 antes de R35 | −0,515464 |
| CMS, tensión equivalente de cada lado | −0,170940 |

Estos números no son el balance final entre chips: dependen de las unidades y
del punto de entrada. La ganancia CMS por corriente inyectada es −256,410 Ω.
El modelo no incorpora variaciones de componentes, corriente de salida no ideal,
impedancia del amplificador, recorte físico ni ruido.

## Implementación y validación

La transición exacta del sistema lineal ideal con entradas constantes por
intervalo se obtiene mediante exponencial de matriz, a 192/384 kHz (ZOH).
Se contrasta con autovalores independientes y divisores de impedancia.
Las entradas sintetizadas deberán tener un tratamiento de muestreo coherente;
esto no sustituye al remuestreo y antialias pendientes.

La matriz completa tiene siete filas por once columnas. Sólo 28 términos son
no nulos y se programan en una secuencia dispersa, comprobada por el generador.
Un único multiplicador 32×32 y acumulador de 68 bits hacen los productos.
Coeficientes Q30, redondeo al más cercano con empates alejados de cero y límite
de rango de 32 bits. La saturación es una protección numérica, no el recorte
del NJM3403A ni del TEA2025B.

Se capturan las cuatro entradas con `ready=1`. Tras 28 ciclos de productos,
el resultado se confirma en el ciclo 29; la separación mínima entre capturas
es de 30 ciclos. El caso de reloj y muestreo más exigente probado ofrece al
menos 73. Los estados sólo cambian en la confirmación. Una petición ocupada
activa `overrun`; reset y deshabilitación cancelan y borran. No hay CDC.

La batería comprueba todos los estados frente a un modelo entero y, para los
estímulos nominales, frente al cálculo en voltios. Incluye ganancias DC,
separación izquierda/derecha, multitone, ruido determinista, saturación positiva
y negativa de rango, captura de entradas, reset, cancelación y overrun. La
comparación en voltios excluye los tramos deliberadamente saturados; éstos
deben coincidir exactamente con el modelo entero y su indicador de recorte.

Tres negativos introducen entradas vivas, intercambio de canales CMS y escala
OPL incorrecta. Se ejecuta además la regresión original con sus controles
negativos. La síntesis se repite para el nuevo RTL aislado en Cyclone IV/V,
sin atribuir su coste a una composición completa todavía no medida.

```powershell
python -X utf8 tools/mixer_model.py
python -X utf8 tools/mixer_reference.py
python -X utf8 tools/qualify_mixer_equiv.py --output build/mixer-recheck --negative-controls
python -X utf8 tools/simulate.py --output build/hdl-mixer-recheck --negative-controls
python -X utf8 tools/synthesize_mixer_equiv.py --output build/mixer-area-recheck
```

Los directorios deben ser nuevos. `mixer-equiv-validation.json` contiene
resultados y hashes; `mixer-equiv-evidence/` conserva la evidencia propia.
No hay fitting, cierre de temporización, prueba de placa ni firmware en esta
alternativa. El siguiente paso es fijar la conversión digital a estas unidades
y la normalización de salida antes del remuestreo y de cualquier integración.
