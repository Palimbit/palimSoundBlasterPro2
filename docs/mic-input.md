# Entrada de micrófono: previo lineal y referencia AGC

20 de octubre de 2026. Se implementa **un bloque aislado del previo con T2
abierto**. No se integra todavía en `sb_card_mcu`, en la cadena de salida ni
en una máquina. El AGC tiene una referencia numérica no calibrada; no tiene
RTL. La comprobación digital anterior sigue en `adc-dynamic.md`.

## Evidencia del circuito

`tools/mic_reference.py` contrasta 17 grupos de conexiones seleccionadas entre
esquema y PCB del commit Snark Barker
`56ed836bd18a120ae084216a1a2f9f8f1fc77076`, comprueba valores con la BOM y
verifica los 53 archivos contra el inventario. No es una reconciliación de
todo el netlist: MIC1.2 no tiene conexión en el esquema y está a masa en PCB;
los grupos comprobados usan MIC1.3 como masa.

| Recorrido | Componentes nominales y nodos |
|---|---|
| Acoplamiento y filtro | MIC1.1, C30=10 µF, R7/R6=68 kΩ, R5=470 kΩ, C31=1 nF, C32=330 pF, seguidor U5.5/6/7 |
| Amplificador | R8=10 kΩ, C38=10 µF, U5.13/14, R9=470 kΩ y C41=47 pF en realimentación |
| Polarización | R14=100 kΩ a +5VD, R13=39 kΩ a masa, C89=0,1 µF, U5.12 |
| Control de nivel | C40=100 µF, R15/R16=470 Ω, D1/D2=1N4148, C39=10 µF, R17=33 kΩ, base de T2=2N3904 |
| Atenuador | Emisor T2.1 a masa, base T2.2, colector T2.3 entre R8 y C38 |
| Comparador | U6.2 recibe micrófono amplificado; U6.3 recibe DAC sin filtrar; U6.1 llega a U13.26 mediante R26 |

El LM324 usa +5VA y −5VA. El README y el esquema exigen **R_BODGE1=4,7 kΩ
entre U5.4 y U5.14**; no tiene huella en PCB. No debe omitirse al reproducir
la placa. Aquí se registra su carga pero, con amplificador ideal, no altera la
función lineal. Interpretar que ayuda a mantener una rama de salida activa
es una inferencia compatible con la discusión de distorsión de cruce de
[TI SLOA277B, §§4.3–4.4](https://www.ti.com/lit/an/sloa277b/sloa277b.pdf),
no una explicación documentada por el autor de la tarjeta. La corriente
nominal de esa resistencia sería (5−1,40288)/4700 ≈ 0,765 mA.

## Referencia lineal y contrato RTL

Entrada eléctrica `source_volts`: firmado de 32 bits Q28, voltios instantáneos
antes de C30, síncrona al reloj. Sólo se generan coeficientes para **50 MHz y
28,125 MHz**. Impedancia de fuente nula, amplificadores ideales y T2 abierto.
El adaptador promedia intervalos de reloj a 1,536 MHz; la solución exponencial
es exacta para esa media retenida, no para cualquier forma de onda dentro del
intervalo. La cuantización y la aproximación temporal son errores distintos.

Con `h=V(C30 lado R7)−u`, `z=a−b` sobre C31, `b` la salida del seguidor,
`t` el incremento del colector sobre el punto DC e `y` el incremento de salida:

```text
h' = (−h+z+b−u)/(68k·10µ)
z' = (h−2z−b+u)/(68k·1n)
b' = z/(68k·330p) − b/(470k·330p)
t' = (b−t)/(10k·10µ)
y' = (t−b)/(10k·47p) − y/(470k·47p)
Vmic = 5·39/139 + y
```

La carga de R5 impide usar simplemente ganancia 47 para todo el recorrido:
la ganancia nominal calculada a 1 kHz es **36,4744 V/V**, con inversión y
filtrado. Se contrasta la matriz de cinco estados contra una solución nodal
independiente en 1.503 puntos, incluidos tres shunts resistivos de prueba.

`sb_mic_linear.sv` emplea cinco estados Q36 de 40 bits, dos multiplicaciones
40×40 y acumulador de 84 bits. Procesa una ventana en 16 ciclos después de
capturar la media; `valid` sale **30 ciclos después del cierre representado**.
`frame_tag` comienza en cero. No hay backpressure: `overrun` es pegajoso;
`state_clipped` y `adc_clipped` describen el trabajo publicado. Sólo los
relojes indicados están soportados. La síntesis sigue pendiente de fitting y
cierre temporal, especialmente en el camino combinacional de cuantización.

El nivel DC nominal es **1,4028776978 V**. La escala de comparación conserva
el paso Q28 anterior `2912711`, extendido a Q36 por 256. La salida ADC es
`clamp(floor(Vmic/paso),0,255)`; silencio nominal **129**, sin imponer 128.
`microphone_volts` publica voltios Q28; la cuantización no simula tiempos o
offset del LM393, ni sustituye las ocho decisiones SAR de firmware. La futura
integración debe mantener la comparación con cada prueba DAC, no reemplazarla
por este código diagnóstico precalculado.

`reset_n=0` o `enabled=0` borra estados e índice. Todos los condensadores se
inicializan en un **punto DC ya cargado**, no en una rampa de alimentación.
Un reset de puerto DSP no debe borrar la memoria analógica de este bloque;
esta composición aún no existe y el banco sólo verifica reinicio del propio
previo. Perfil de firmware y reset global conservan su contrato anterior.

## AGC: ecuaciones investigadas, parámetros pendientes

`tools/mic_model.py:Agc` añade C40 y C39, diodos de caída constante y un T2
Ebers–Moll bilateral, resolviendo la red mediante integración trapezoidal
implícita y Newton. Las corrientes del transistor incluyen conducción inversa:

```text
F = IS·(exp(Vb/VT)−1); R = IS·(exp((Vb−Vt)/VT)−1)
Ic = F − R/alphaR; Ib = F/betaF + R/betaR
alphaR = betaR/(betaR+1)
p = Vmic−V(C40)
i1 = min(0,(p+VD)/470); i2 = max(0,(p−Ve−VD)/470)
```

La referencia supone VD=0,6 V, IS=10⁻¹⁴ A, betaF=100, betaR=1 y VT=25,85 mV.
Son **supuestos exploratorios**, no un ajuste del 2N3904 ni del 1N4148. Se
varía VD a 0,45/0,75 V, betaR a 10/50 y la rejilla de 192 a 384/768 kHz.
La respuesta depende fuertemente de esos parámetros: en el estímulo de 1 kHz
la media de salida cambia aproximadamente entre 1,00 y 1,40 V; la variación
AC medida frente a T2 abierto es pequeña. No se interpreta este resultado como
la compresión real de la tarjeta ni se introduce un compresor genérico.

El producto R17·C39=0,33 s **no determina por sí solo** el tiempo de recuperación:
la base y los diodos cargan esa red. Tampoco se simulan rampa de polarización
(RC nominal 2,806 ms), límites de alimentación, slew, distorsión de cruce,
offset/corriente de entrada, temperatura o impedancia del micrófono.
El [LM324 de TI, revisión SLOS066AE](https://www.ti.com/lit/ds/symlink/lm324.pdf)
permite identificar pines y limitaciones del amplificador original; no se
confunden sus especificaciones con las variantes LM324B.
Las curvas del [2N3904 de onsemi](https://www.onsemi.com/download/data-sheet/pdf/2n3904-d.pdf)
y del [1N4148 de Vishay](https://www.vishay.com/docs/81857/1n4148.pdf)
no justifican por sí solas los parámetros inversos o una caída fija para toda
esta operación. Falta obtener un modelo contrastado o mediciones del circuito.

Se comprueba el Jacobiano por diferencias finitas y, con IS=0, la integración
implícita converge hacia la solución lineal exponencial: 21,57/5,38/1,35 µV
de diferencia máxima a 192/384/768 kHz en el estímulo documentado. Son pruebas
de ecuaciones y del integrador, no de fidelidad de los semiconductores.

## Validación y recursos

Resultados, hashes y evidencias en `mic-input-validation.json` y
`mic-input-evidence/`. Verilator e Icarus comprueban estados enteros, escala
ADC, recorte, índices y reinicio para ambos relojes, 66.560 ventanas por reloj
y simulador. Dos mutantes RTL deben rechazarse: conservar estados al reiniciar
y forzar polarización a código 128. La regresión original se repite con sus
controles negativos. Los valores de área se publican en el informe generado:
son Analysis & Synthesis del previo aislado, incluido su promediador; excluyen
AGC, MCU, ROM, OPL, CMS, ISA y plataforma. No se suman a mapas históricos como
si fueran el fitting de una tarjeta completa. No aparece RAM inferida ambigua.

```powershell
python tools/characterize_mic.py --output build/mic-model-final
python tools/check_mic_open_transistor.py --output build/mic-open-transistor-final
python tools/qualify_mic_linear.py --output build/mic-linear-qualified
python tools/qualify_mic_four_state.py --output build/mic-four-state-qualified
python tools/synthesize_mic_linear.py --output build/mic-linear-area-final
python tools/simulate.py --output build/hdl-mic-linear-final --negative-controls
python tools/package_mic_input.py
```

Cada ensayo necesita un directorio nuevo; el empaquetador usa los nombres
indicados. Herramientas locales y dependencias siguen en `toolchain.md`.
El nuevo RTL, referencias matemáticas y banco aislado son MIT. Se conservan
las licencias de las composiciones existentes. No hay firmware, referencia,
ejecutable ni archivo de programación en la entrega.

Siguiente paso: contrastar el AGC y escoger una aproximación equivalente con
error declarado antes de fijarla en RTL; después componer la entrada con el
comparador del MCU y ambas ROM locales. El ADC/códec y la calibración de una
plataforma concreta pertenecen a una fase posterior.
