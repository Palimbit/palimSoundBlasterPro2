# AGC de micrófono: contraste independiente del circuito

20 de octubre de 2026. Continuación de `mic-input.md`. Se contrasta el modelo
no lineal propio con **ngspice 47**, mediante una descripción nodal separada
de resistencias, condensadores, fuentes y transistor. Se añade una variante
con modelos publicados por Diotec para 2N3904 y 1N4148. Es una comprobación
de ecuaciones y sensibilidad; **no calibra la tarjeta original ni añade AGC
en RTL**. Las fuentes RTL y sus estimaciones de área anteriores se conservan.

## Qué se compara

La topología de los 17 grupos seleccionados sigue contrastándose contra
esquema y PCB de [Snark Barker, Eric Schlaepfer, commit fijado](https://github.com/schlae/snark-barker/tree/56ed836bd18a120ae084216a1a2f9f8f1fc77076)
y los 53 archivos del inventario. El previo se describe por
sus nodos físicos; el simulador no ejecuta nuestra matriz de estados ni el
integrador de Python. El transistor del caso `assumed` usa el dispositivo
NPN de SPICE con IS=10⁻¹⁴ A, BF=100 y BR=1, sin capacidades parásitas.
Los diodos mantienen la hipótesis de caída 0,6 V, con resistencia de conducción
0,1 Ω y fuga equivalente de 10¹² Ω para evitar un nodo flotante en DC.
Estas aproximaciones se declaran, no se presentan como parámetros medidos.

Los amplificadores siguen sin límites de tensión, corriente o velocidad:
seguidor de ganancia unidad y amplificador diferencial de ganancia abierta
10⁶. Se mantiene la carga de R_BODGE1. No se simulan distorsión de cruce,
offset ni el arranque de alimentación. Se obtiene primero el punto DC.

Se aplica la misma señal propia retenida a 48 kHz: seno de 1 kHz a 3 mV,
40 mV entre 20 y 220 ms y después 3 mV hasta 600 ms. Las transiciones se
aproximan por rampas de 1 ns, con todos los puntos declarados al simulador.
La salida se interpola en una rejilla uniforme de 192 kHz. El integrador
independiente usa Gear de orden máximo dos, tolerancia relativa 10⁻⁶ y paso
máximo 1 µs, repetido a 0,25 µs en los dos casos activos.

La comparación con las ecuaciones propias usa los mismos extremos de
intervalo y VT=kT/q a 300 K. El criterio finito es 2 mV para el máximo de
la diferencia de salida; incluye discretización, ganancia abierta finita,
resistencias de regularización y constantes térmicas, no sólo error aritmético.
El refinamiento SPICE tiene criterio separado de 0,5 mV. Los resultados
concretos y las diferencias de cada caso están en `agc-spice-validation.json`.

## Modelos del fabricante y límites de importación

Los modelos se descargan de las páginas de
[2N3904](https://diotec.com/en/product/2N3904.html) y
[1N4148](https://diotec.com/en/product/1N4148.html) de Diotec; sus archivos
indican fechas 2017-12-13 y 2017-11-21. Se guardan íntegros y con hash bajo
`work/agc-research`, sin incorporarlos a fuentes ni entregas. El proveedor
presenta valores de ejemplo basados en parámetros de hoja de datos: su
publicación no acredita un ajuste a los componentes concretos de una SB 1.0.

El modelo 2N3904 calcula IS a partir de Ices/2 y no especifica BR; SPICE
conserva el valor predeterminado 1 para BR.
Por tanto, **obtener un modelo de fabricante no resuelve la incertidumbre de
la ganancia inversa** que motivó esta investigación. El importador usa modo
LTspice, sin editar los archivos descargados. ngspice ignora `vpk`, `iave`,
`bvcbo` y `bvbe`: parámetros de clasificación o ruptura, registrados en cada
ensayo. Este contraste no acredita operación en ruptura ni máxima corriente.
El comportamiento de importación y los valores predeterminados están en
el [manual de ngspice, §§7.3 y 12.11.6](https://ngspice.sourceforge.io/docs/ngspice-manual.pdf).

Se registran el ejecutable, las DLL, la inicialización y los archivos de
modelo por SHA-256. La distribución portátil procede del
[proyecto ngspice](https://ngspice.sourceforge.io/download.html), versión 47
compilada el 11 de agosto de 2026. La huella comprueba identidad con la descarga
HTTPS registrada; no se atribuye una firma digital del editor no comprobada.
No se ejecuta ningún programa de la referencia Snark Barker.

## Por qué C38 importa

La poca variación AC del modelo anterior no justifica sustituir la red por
un compresor. Con amplificador ideal, C38 conecta el colector a la entrada
inversora, que se mantiene cerca de masa incremental. Para un shunt resistivo
fijo `g` (siemens), la razón entre las transferencias con/sin shunt es:

```text
H(g)/H(0) = (1+s·R8·C38)/(1+R8·g+s·R8·C38)
R8 = 10 kΩ; C38 = 10 µF
```

`tools/analyze_agc_shunt.py` contrasta esta razón con la solución matricial
de cinco estados en 404 puntos. Un shunt de 1 kΩ sólo cambia −0,00132 dB a
1 kHz bajo estas hipótesis. Para alcanzar media potencia (−3,0103 dB) harían
falta aproximadamente 161,7 Ω a 100 Hz, 15,94 Ω a 1 kHz o 3,98 Ω a 4 kHz.
Son resistencias equivalentes de una linealización; **no son valores medidos
del transistor**, ni un límite universal para una red conmutada/no lineal.

Como diagnóstico deliberado se cambia C38 a 10 nF exclusivamente en una
simulación aislada. Esa red tiene una respuesta claramente distinta y debe
rechazarse al compararla con la referencia nominal. No se cambia el valor de
la tarjeta ni del RTL. También se simula T2 con colector/emisor intercambiados
y se rechaza usar la trayectoria con T2 abierto como referencia del AGC activo.
Estos controles detectan errores concretos; no son certificación del esquema
completo ni de los componentes físicos.

## Interpretación y continuación

Se comparan por separado el valor medio, RMS AC, envolvente de C39 y retorno
tras reducir la entrada. Desplazamiento DC, recorte ADC y compresión AC no
son la misma medida. El resultado dependiente de parámetros se conserva tal
cual; no se ajusta para producir una atenuación esperada.

El modelo propio obtiene así un contraste de topología/solver independiente.
Queda medir o contrastar una variante de transistor con parámetros inversos
fundamentados y añadir la respuesta pertinente del LM324. Antes de congelar
un AGC FPGA se deben fijar el comportamiento objetivo, su rango y tolerancia.
Después se podrá integrar el previo con el comparador del MCU y ambas ROM
locales manteniendo las decisiones SAR, los resets y la selección de perfil.

## Reproducción y entrega

```powershell
python tools/acquire_agc_spice.py
python tools/qualify_agc_spice.py --output build/agc-spice-final
python tools/analyze_agc_shunt.py --output build/agc-shunt-final
python tools/simulate.py --output build/hdl-agc-spice-final --negative-controls
python tools/package_agc_spice.py
```

Los directorios de ensayo deben ser nuevos. El empaquetador usa los nombres
indicados. Los primeros intentos fallidos se conservan localmente como
diagnóstico, no como evidencia aprobada: sintaxis PWL, compatibilidad de
bibliotecas y convergencia con ganancia abierta extrema se corrigieron antes
de la ejecución identificada. No se modifica el modelo matemático anterior.

La entrega contiene herramientas propias MIT, informes, estímulos y trazas,
con licencias anteriores preservadas. Excluye bibliotecas de fabricante,
simulador, firmware, referencia y archivos para programar FPGA. Los informes
históricos de área se verifican por sus hashes; no hay nuevo RTL, fitting,
integración de máquina o ensayo en placa.
