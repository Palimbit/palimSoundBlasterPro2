# Mute y acoplamiento del recorrido DSP

18 de octubre de 2026. `sb_dac_switched.sv` añade una alternativa separada al
modelo lineal anterior. Sigue siendo un bloque aislado: no sustituye la tarjeta
digital ni el ADC ideal. Las fuentes y resultados anteriores se conservan.

## Circuito representado y supuestos

Se usan el DAC ideal, R10/R11/R12, C51/C35, la rama DSP de U11 y, por primera
vez, **C42=10 µF, R4=10 kΩ y C36=1.000 pF**. La terminación elegida es una
resistencia de prueba explícita de **10 kΩ**. No es una determinación del valor
total de S2 ni un modelo del cursor, su ley o la carga del TEA2025B.

El [esquema y PCB fijados](https://github.com/schlae/snark-barker/tree/56ed836bd18a120ae084216a1a2f9f8f1fc77076)
se leen sin alterarlos. Se verifican los once grupos anteriores del esquema y
siete grupos adicionales de pads del PCB, incluida la conexión de P2.0, pin 21
del MCU, a R27 y la red de base de T1. Los valores nuevos se contrastan con BOM.
Esto no sustituye una revisión eléctrica completa.

El `mute` de este bloque significa **transistor ideal ya conduciendo**. No es
una simulación directa de la señal P2.0: quedan fuera R27/C52 como controlador
de base, umbral, ganancia, saturación, almacenamiento y tiempo de conmutación
del 2N3904. Amplificadores y DAC también siguen siendo ideales.

## Cinco estados en tensión

Se almacenan cinco tensiones: `z = V(C51) = nodoA − y`, `y = V(C35)`, la salida
del mezclador `m`, `c = V(C42) = m − nodoTrasC42` y `v = V(C36)`, salida sobre
la terminación. Sin mute:

```text
dz/dt = [u/R10 − z·(1/R10+1/R11) − y/R10] / C51
dy/dt = [z/R11 − y/R12] / C35
dm/dt = [−(10k/27k)·y − m] / (10k·1000p)
dc/dt = [m − c − v] / (R4·C42)
dv/dt = [(m − c − v)/R4 − v/Rcarga] / C36
```

Al activar el clamp ideal, `nodoA=0` y `z=−y`. La tensión de C35 se conserva
en el instante de conmutación y después decae con constante
`(R11 || R12)·C35`, unos 19,6 µs. La salida del mezclador y las cargas de
acoplamiento continúan evolucionando; no se borran por activar el mute.

En esta idealización, el amplificador puede entregar un impulso de corriente
para imponer el nuevo valor de C51. Por eso su tensión se proyecta a `−y` y
no se impone continuidad a ese estado. El modelo no cuantifica ese impulso ni
sus límites físicos. Al desmutear se conservan los estados alcanzados.

La red de salida bloquea la continua en régimen permanente, pero genera una
cola al cambiar la tensión del mezclador. Con la terminación indicada, su polo
lento corresponde aproximadamente a **0,2 s**. La simulación registra una cola
finita; no llama silencio a todo el período en que el mute está activo.

## Discretización y aritmética

Las transiciones se calculan con la exponencial de la matriz del circuito y
entrada retenida durante cada intervalo (**ZOH**), a 192 o 384 kHz. Esto resuelve
el sistema lineal ideal entre límites de muestra; no representa cambios de P1
o del transistor que ocurran en mitad de ese intervalo.

Un cálculo por serie de Taylor con escalado se contrasta con un cálculo
independiente mediante autovalores usando NumPy. La función continua de los
estados se compara también con las funciones de transferencia separadas del
filtro, mezclador y red de acoplamiento. Los coeficientes Q30 se generan en un
archivo propio y su correspondencia con las ecuaciones se verifica antes de
compilar. No hay datos de firmware ni tablas extraídas de emuladores.

Los estados son enteros de 32 bits con **28 bits fraccionarios por voltio**,
rango de −8 a casi +8 V. Difieren de las unidades Q20 del módulo anterior.
Hay un multiplicador compartido de 32×32 bits y acumulador de 68 bits. Se
redondea al más cercano, con empates alejándose de cero, y se detecta saturación.

Se captura una muestra sólo con `ready=1`. La salida se confirma 31 ciclos
después de esa captura; el presupuesto entre capturas es de 32 ciclos. Los
intervalos de muestra probados proporcionan al menos 73 ciclos. Una petición
durante el cálculo activa `overrun`, persistente hasta reset o deshabilitación.
Los estados sólo cambian al confirmar el resultado. Hay un único reloj.

## Verificación y alcance

Se prueban ambos relojes (50 y 28,125 MHz) y ambas frecuencias de muestreo.
Los estímulos incluyen continua con mute/desmute, tres tonos, datos y mute
pseudoaleatorios, una cola de descarga de medio segundo, reset, deshabilitación
y una petición durante el cálculo. Cada muestra se compara bit a bit con un
modelo entero y con otro modelo en voltios. Se comprueban latencia, conservación
de salida y la relación `z=−y` durante el clamp ideal.

Un banco separado cambia DAC y mute mientras se ejecuta el MAC, compara con
una instancia que conserva las entradas y comprueba cancelación por reset y
deshabilitación. Un negativo sustituye el mute capturado por el vivo y debe
fallar; evita mezclar dos modos dentro de una misma transición.

Los negativos introducen dos errores: sustituir el mute por código DAC cero,
o borrar los estados al mutear. Se repite la regresión original con sus
negativos y se sintetiza el nuevo bloque aislado en ambas FPGA y a ambas frecuencias.
Resultados, errores reales, hashes y límites figuran en
`dac-switched-validation.json`. La reducción de multiplicadores se compara
con la versión paralela anterior; las funciones y latencias de ambos bloques
son distintas. No se suman estas cifras a la tarjeta como estimación de fitting.

Quedan por establecer el potenciómetro completo, la etapa de potencia y sus
cargas, el transistor y amplificadores reales, AGC, otras fuentes de audio,
remuestreo y conexión a la tarjeta. No hay medición física, fitting ni cierre
de temporización. Los archivos nuevos son MIT.

## Reproducción local

```text
python tools/dac_switched_model.py
python tools/switched_reference.py
python tools/qualify_dac_switched.py --output build/dac-switched-final --negative-controls
python tools/qualify_dac_transactions.py --output build/dac-switched-transactions
python tools/synthesize_dac_switched.py --output build/dac-switched-area
python tools/simulate.py --output build/hdl-dac-switched --negative-controls
python tools/plot_dac_switched.py
python tools/package_dac_switched.py
```

Los directorios de salida deben ser nuevos. NumPy y Matplotlib se instalan en
la carpeta local descrita en `dac-linear.md`. Las dependencias de terceros,
firmware, PDF, ejecutables y bitstreams siguen fuera de la entrega.
