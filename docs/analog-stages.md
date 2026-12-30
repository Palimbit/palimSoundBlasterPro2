# Primeras ecuaciones de la sección analógica

18 de octubre de 2026. Son cálculos de pequeña señal para etapas concretas,
derivados del [esquema y BOM fijados de Snark Barker](https://github.com/schlae/snark-barker/tree/56ed836bd18a120ae084216a1a2f9f8f1fc77076).
No son mediciones ni un modelo terminado de la tarjeta. El esquema se conserva
intacto y no se reproduce aquí. Los valores empleados se comprueban tanto en
el esquema como en la BOM; sus hashes constan en la evidencia.

## Filtro del DAC

Se toma como entrada el terminal izquierdo de R10 y como salida DIGITAL_OUT.
El modelo supone U5A como seguidor ideal y el transistor de mute abierto.
Excluye la red anterior, la impedancia real del amplificador y la conversión
de corriente del DAC.

R10 = 39 kΩ y R11 = 68 kΩ forman las dos ramas en serie. R12 = 470 kΩ y
C35 = 330 pF conectan la entrada del seguidor a masa. C51 = 2.200 pF conecta
el nodo entre resistencias a la salida del seguidor. Con R1=R10, R2=R11,
R3=R12, C1=C51 y C2=C35:

```text
H(s) = 1 / (a0 + a1·s + a2·s²)
a0 = 1 + (R1+R2)/R3
a1 = (R1+R2)·C2 + R1·R2·C1/R3
a2 = R1·R2·C1·C2
```

El cálculo da ganancia continua **0,81456**, frecuencia natural **4.018,87 Hz**
y **Q=1,01873**. La frecuencia natural no es una medida del corte a −3 dB de
toda la tarjeta. La evaluación del polinomio coincide con una resolución
separada de las ecuaciones nodales en 401 frecuencias de 10 Hz a 100 kHz.

## Mezclador estéreo

U11C y U11B son etapas inversoras. Cada realimentación usa 10 kΩ en paralelo
con 1.000 pF. Para un amplificador ideal, la contribución de cada entrada es
`−Rf/Rin / (1+s·Rf·Cf)`, midiendo la señal en su resistencia de entrada:

| Entrada | Resistencia | Ganancia continua ideal |
|---|---|---|
| DIGITAL_OUT, DSP | R25/R22, 27 kΩ | −0,37037 |
| OPL2 | R28/R31, 15 kΩ | −0,66667 |
| CMS derecho/izquierdo | R29/R30, 47 kΩ | −0,21277 |

El polo de realimentación ideal está en **15.915,49 Hz**. Estas ganancias
no convierten directamente muestras digitales a tensión: faltan la escala,
impedancia y conversión de cada fuente. Tampoco incluyen condensadores de
acoplamiento, volumen, carga, TEA2025B ni sus límites. El símbolo de U11 usa la
biblioteca LM324, pero su valor explícito y la BOM son **NJM3403A**; no debe
asumirse que sus límites reales son los de U5, que sí es LM324.

## Siguiente implementación

Antes de trasladar estas etapas a un filtro digital hay que completar las
redes que las preceden y siguen, fijar la frecuencia de muestreo y obtener la
escala de DAC, CMS y OPL. También faltan AGC y filtro de micrófono, mute,
volumen y saturación. La referencia numérica se genera con
`tools/characterize_analog.py`; la mezcla RTL actual conserva su aproximación
anterior y todavía no incorpora estos coeficientes.
