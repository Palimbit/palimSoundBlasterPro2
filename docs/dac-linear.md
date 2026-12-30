# Recorrido lineal opcional del DAC

18 de octubre de 2026. Se añaden módulos separados en `rtl/analog/` para
simular el DAC de ocho bits, su conversión a tensión, el filtro U5A y la rama
DSP del mezclador U11. No se conectan todavía a las composiciones de tarjeta;
los módulos y resultados anteriores permanecen intactos.

## Circuito y unidades

El [esquema fijado de Snark Barker](https://github.com/schlae/snark-barker/blob/56ed836bd18a120ae084216a1a2f9f8f1fc77076/SnarkBarker.sch)
y su BOM identifican R38=2,70 kΩ, R18=1,50 kΩ, R10=39 kΩ, R11=68 kΩ,
R12=470 kΩ, C51=2.200 pF y C35=330 pF. `tools/dac_topology.py` comprueba
once grupos de conexiones, su separación y las referencias de alimentación,
leyendo símbolos, orientaciones, hilos y etiquetas de los archivos originales.
Es una comprobación parcial del circuito, no una verificación eléctrica completa.

La [hoja de datos DAC0808 de Texas Instruments](https://www.ti.com/lit/ds/symlink/dac0808.pdf),
figura 1 y definición del convertidor, permite establecer la escala nominal.
Con referencia ideal de +5 V y amplificador ideal:

```text
Iref = 5 V / 2.700 Ω
Iout = Iref × código / 256
V(U5C) = +1.500 Ω × Iout
```

La polaridad es positiva en U5C porque el DAC absorbe corriente del nodo de
suma. El código 255 corresponde nominalmente a unos +2,767 V en ese punto.
No se ha eliminado el desplazamiento continuo ni supuesto que el código 128
equivale a cero voltios. La rama inversora del mezclador cambia el signo.

Las salidas son enteros con signo de 24 bits, **20 bits fraccionarios por
voltio**: 1 V corresponde a 1.048.576 unidades. Se refieren a DIGITAL_OUT y
al mezclador antes del acoplamiento de salida. No son muestras PCM de 16 bits
listas para conectar directamente al mezclador anterior.

## Aproximación digital

`sb_linear_biquad.sv` usa aritmética con signo, coeficientes Q28, acumulación
de 64 bits, redondeo al más cercano con empates alejándose de cero y saturación
a 24 bits. Conserva su salida entre muestras y borra el estado al deshabilitarse
o recibir reset global. `sb_dac_linear.sv` compone dos etapas, cada una con
una latencia de un ciclo del reloj de sistema.

Los coeficientes proceden de las ecuaciones de `analog-stages.md` mediante
transformación bilineal sin predeformación de frecuencia. Hay dos selecciones
estáticas: **192 kHz y 384 kHz**. El banco genera sus habilitaciones racionales
en un único dominio de reloj, a 50 o 28,125 MHz. La secuencia de muestras es
uniforme en el modelo; los intervalos de reloj del habilitador alternan entre
los dos enteros contiguos necesarios.

Se distingue entre el error de aritmética fija frente al modelo discreto en
coma flotante y la diferencia de este último frente a la función analógica.
El segundo depende de la frecuencia y no desaparece por usar más bits. La
salida de 384 kHz reduce esa diferencia en banda audible, a costa de requerir
una cadena de muestreo adecuada cuando se integre.

En la ruta completa hasta la rama de mezcla, a 18 kHz la transformación
bilineal introduce −0,6707 dB a 192 kHz y −0,1648 dB a 384 kHz respecto al
circuito ideal continuo. Esa diferencia es mayor que el error numérico y no
debe confundirse con una medición de fidelidad frente a hardware.

## Verificación

Cada combinación de reloj y frecuencia de muestreo procesa **202.752 muestras**:
cero, impulso, escalón máximo, los 256 códigos mantenidos, siete tonos de
100 Hz a 18 kHz, una secuencia pseudoaleatoria y retorno al silencio tras
deshabilitar. Se comprueban ambas latencias, conservación entre muestras,
limpieza de estado, ausencia de saturación en el rango nominal, cadencia,
igualdad bit a bit con un modelo entero y error frente a un modelo en voltios.

La amplitud de los tonos se estima mediante ajuste de seno, coseno y continua,
sin exigir períodos enteros. Se compara con la función de transferencia
discreta y se registra aparte la diferencia frente al circuito ideal continuo.
Las tolerancias son 1 mV para muestras y continua, y 0,02 dB para la ganancia
discreta medida. Los errores realmente obtenidos constan en
`dac-linear-validation.json`, no sólo los umbrales.

Dos controles negativos cambian sólo copias locales del RTL: eliminan el filtro
o invierten el signo del mezclador. Ambos deben ser rechazados. Se ejecuta
también la regresión original con sus controles negativos. La síntesis nueva
estima exclusivamente este bloque aislado en ambos dispositivos y a ambas
frecuencias de muestreo; no representa el coste total de una tarjeta integrada.

## Límites y continuación

El modelo supone DAC lineal, referencia exacta, amplificadores ideales y
transistor de mute abierto. No reproduce tolerancias, impedancia de salida,
offset, settling del DAC, ancho de banda, slew rate, clipping físico ni ruido.
Tampoco incluye CMS/OPL como tensiones, otras entradas del mezclador,
condensadores de acoplamiento, potenciómetro, TEA2025B, altavoces ni AGC.

El mute físico conecta a masa el nodo entre R10 y R11 y cambia la dinámica
del filtro. Forzar simplemente el código DAC a cero no reproduce ese circuito;
se deja explícitamente pendiente. También faltan reconstruir los instantes
reales de cambio de P1, resolver sobremuestreo/remuestreo y conectar la salida
a la tarjeta. No se ha conectado este bloque a la entrada del ADC ideal.

No hay fitting, cierre de temporización, mediciones de placa ni firmware en
el paquete. Los nuevos módulos, modelos y pruebas son MIT y no incorporan
fuentes de los chips musicales ni del firmware.

## Reproducción

Desde la raíz, con las herramientas locales ya descritas y directorios nuevos:

```text
python tools/dac_topology.py
python tools/qualify_dac_linear.py --output build/dac-linear-qualified --negative-controls
python tools/synthesize_dac_linear.py --output build/dac-linear-area
python tools/simulate.py --output build/hdl-dac-linear --negative-controls
python tools/plot_dac_linear.py
python tools/package_dac_linear.py
```

La gráfica usa Matplotlib 3.11.2 y NumPy 2.5.4. Si faltan, pueden instalarse
localmente con `python -m pip install --target work/plot-deps matplotlib==3.11.2 numpy==2.5.4`.
El generador reconoce esa carpeta sin cambiar la instalación global.
Las fuentes y trazas llevan hashes.
