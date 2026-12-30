# DAC del MCU, mute por eventos y suma con OPL/CMS

20 de octubre de 2026. La composición local de prueba ya sustituye el término
DSP sintético por **P1 y P2.0 del JT8051 ejecutando firmware local**. Conserva
OPL/CMS y sus ramas anteriores. No cambia `sb_card`, el selector de perfiles,
la memoria IRAM ni las dependencias fijadas. El backend de volumen, acoplamiento,
FIR y PCM todavía no está conectado a esta suma.

Actualización de producción, 24 de octubre: `sb_card_mcu` ya exporta
`dac_mute=P2.0` junto a `dac_raw=P1`; [la composición nueva](production.md)
usa ambos puertos sin observación jerárquica. La descripción siguiente documenta
el banco y los límites de su revisión original.

## Por qué hay una rama nueva

El PCM público del MCU ya aplica mute y centra el byte. No basta para
reconstruir el DAC unipolar y el estado de los condensadores. La nueva rama
`sb_dsp_event_filter` recibe el byte crudo P1 y el mute P2.0. En este banco
el byte usa el puerto `dac_raw` existente y P2.0 se observa por jerarquía;
exportarlo como interfaz de una composición futura sigue pendiente.

La escala nominal del DAC es `(5/2700) × 1500 × código/256` voltios. Se
representan C51/C35 y la contribución DSP a la mezcla: ganancia −10k/27k y
polo de 10k / 1 nF. Son los tres primeros estados de `dac_switched_model.py`,
sin duplicar su acoplamiento de salida ni volver a pasar por el mezclador
completo. OPL/CMS aportan sus contribuciones ya filtradas en las mismas unidades
Q28, con las escalas de ingeniería anteriores aún sin calibración relativa.

**P2.0 controla un clamp ideal instantáneo en este modelo.** Sigue sin modelarse
la red de base R27/C52, umbral, saturación, almacenamiento y conmutación del
transistor. Es una mejora de la representación temporal del modelo ideal,
no una validación del transistor real, del DAC0808 ni de los amplificadores.
El arranque analógico es una época con estados cero, no una simulación de
encendido y polarización de la placa.

## Integración sin perder eventos

Se divide el tiempo en cierres racionales de 1,536 MHz y, además, en **cada
cambio observado del byte DAC o del mute a resolución del reloj**. No se
promedian valores a ambos lados del cambio. Cada tramo almacena duración,
byte y modo; una cola de ocho trabajos absorbe las colisiones entre un evento
y un cierre. En una misma arista pueden encolarse dos tramos consecutivos.

El convenio es idéntico al de las otras ramas: el valor observado antes de
la arista `c` representa el intervalo `[c−1,c)`. Las duraciones posibles son
1–33 ciclos a 50 MHz y 1–19 a 28,125 MHz. Se calcula la exponencial exacta
de la matriz para cada duración y modo, cuantizada Q30. Un MAC de 32×32 y
acumulador de 68 bits actualiza los tres estados Q28, con redondeo simétrico
y saturación señalizada. Las tablas son propias, sin firmware.

Al mutear se conserva la tensión `y` de C35 y se impone `z=−y` para C51;
después `y` decae con `(68k || 470k) × 330 pF`. La salida de mezcla conserva
su estado. Al desmutear se parte de los estados alcanzados. La proyección de
C51 implica el impulso ideal ya descrito en `dac-switched.md`; no se cuantifica
su corriente física. Los polos DSP y su inversión se aplican una sola vez.

Un trabajo ocupa doce ciclos de servicio. La cola no admite cambios arbitrarios
a una frecuencia superior a su capacidad. Si se llena, `overrun` queda activo
y el bloque se detiene hasta reset/deshabilitación: **el fallo es explícito**.
No hay `ready` hacia las señales del MCU ni se ralentiza su ejecución.
Los casos nativos y el estrés documentado prueban su capacidad concreta;
otros programas y patrones extremos deberán ampliar esa cobertura.

Se publica cada cuatro u ocho cierres rápidos con tag de 32 bits. El instante
representado sigue siendo el cierre de 384/192 kHz, aunque el cálculo termine
después. `sb_audio_frame_sum` reúne ese tag con OPL/CMS, cuya publicación
continúa a cierre +25 ciclos. La salida de la suma carece de backpressure;
el futuro backend deberá admitir todo el caudal.

El reset global/deshabilitación cancela cola y cálculo, pone los estados a
cero y comienza por tag cero. **El reset de puerto DSP no llega a esta rama**:
se observan los cambios de P1/P2 producidos por ese reset mientras la época
de audio, OPL/CMS y sus estados continúan. No hay CDC.

## Comprobaciones reproducibles

La matriz se contrasta con una solución modal independiente para todas las
duraciones de ambos relojes y modos, y la respuesta sin mute con la impedancia
analítica DAC→filtro→mezcla. El desacuerdo máximo de matriz es 3,34e−16.
El modelo flotante sigue los mismos tramos físicos, sin promediar entrada:
su composición equivale a la solución continua ideal entre eventos.

`qualify_native_dsp_alignment.py` ejecuta Creative 2.02 y Anchor 2.01,
50/28,125 MHz y 192/384 kHz. Cada recorrido tiene 16.384 muestras: DAC directo
con extremos, 128 bytes PCM por DMA comprobados contra P1, mute y cambios de
código silenciados, reanudación y reset DSP en marcha. Se comprueban cada
tramo, los tres estados DSP, su publicación etiquetada, las contribuciones
OPL/CMS y la suma completa. La captura ADC, ADPCM y perfiles HDL no forman
parte de este banco. Pasa también la regresión original con sus negativos.

En el caso D3 posterior al bloque DMA se observa una rampa propia del firmware:
el código baja de 74 a 1 antes de activar P2.0. Los pasos interiores son
aproximadamente 101 µs en Creative y 103 µs en Anchor, según las trazas JT8051
de ambos relojes y tasas. El paquete comprueba la secuencia completa y registra
los mínimos/máximos de ciclos. No se atribuyen esos tiempos a silicio medido;
la gráfica separa esa evolución anterior al clamp de la descarga RC posterior.

`qualify_dsp_events.py` utiliza Icarus de cuatro estados, sin MCU/firmware:
8.192 salidas en cuatro configuraciones, cambios pseudoaleatorios de código
y mute, y **todas las duraciones posibles en ambos modos**. Comprueba cada
estado, colisiones, desbordamiento deliberado con parada, reset, cancelación
de un cálculo al deshabilitar y reinicio del índice. Los valores de error y
los recuentos finales constan en `native-dsp-audio-validation.json`.

El primer sondeo `build/native-dsp-probe` conservó un fallo del banco: los
comandos podían terminar después del número de muestras fijado inicialmente.
Se amplió la duración y se fijaron las pausas respecto a la terminación real
de los comandos. Ese sondeo no es la evidencia de aprobación final y no
motivó un cambio del RTL.

`build/native-dsp-qualified` pasó los ocho recorridos positivos, pero se
detuvo al verificar un negativo: la alteración del mute cambiaba primero
sus metadatos y el runner esperaba el fallo aritmético posterior. Se ajustó
el negativo para alterar sólo la selección de coeficientes, manteniendo la
comprobación de metadatos. `build/native-dsp-final` repite la batería completa
con esa distinción y las identidades de ambos HEX exigidas explícitamente.
No se modificó el RTL al reparar el negativo.

## Alcance y reproducción

```powershell
python -X utf8 tools/qualify_native_dsp_alignment.py --output build/native-dsp-repeat --negative-controls
python -X utf8 tools/qualify_dsp_events.py --output build/dsp-event-stress-repeat
python -X utf8 tools/synthesize_dsp_event.py --output build/dsp-event-area-repeat
python -X utf8 tools/simulate.py --output build/hdl-native-dsp-repeat --negative-controls
python -X utf8 tools/package_native_dsp_audio.py
```

Las carpetas de los runners deben ser nuevas. Se necesitan las dependencias
locales fijadas y ambos HEX ya identificados; el empaquetador selecciona las
ejecuciones registradas, no cualquier carpeta de repetición. Los hashes de
fuentes, generados JT8051, ROM y dependencias OPL se comprueban antes/después.
Las ROM se ejecutan sólo en la simulación local autorizada, sin programación
de placa. No se incluyen sus bytes, microcódigo, referencias o herramientas
en el paquete. Los generadores/RTL propios nuevos y el banco aislado son MIT;
el banco con MCU/OPL/CMS es GPL-3.0-or-later, con dependencias sin modificar.

El área publicada corresponde sólo a `sb_dsp_event_filter` en ocho pasadas
Analysis & Synthesis, sin fitting, Fmax ni placa. La cola se implementa en
registros. La tarjeta completa y la futura cadena de audio necesitan una
síntesis conjunta; no debe añadirse el área aislada al total histórico como
si fuera una nueva medición integrada.

| Reloj / salida | Cyclone V: ALM estimadas | Cyclone IV E: LE | Registros |
|---|---:|---:|---:|
| 50 MHz / 192 kHz | 1.338 | 3.033 | 869 |
| 50 MHz / 384 kHz | 1.332 | 3.032 | 868 |
| 28,125 MHz / 192 kHz | 1.092 | 2.488 | 873 |
| 28,125 MHz / 384 kHz | 1.055 | 2.488 | 872 |

Todos los casos usan cuatro bloques DSP en Cyclone V u ocho elementos
multiplicadores de 9 bits en Cyclone IV E, sin bits de RAM. Las tablas de
duraciones y la cola se realizan en lógica/registros, sin aviso 276027.
Los informes conservan dos avisos 10230 de conversión de anchura en las
expresiones de edad y fase de salida: sus rangos son como máximo 33 y 7,
respectivamente, dentro de los registros de seis y dos/tres bits. No son
avisos de RAM; las simulaciones recorren todas esas duraciones y fases.

Queda componer el volumen y acoplamiento común, FIR y normalizador PCM, validar
caudal, reset, recorte y transitorios del conjunto y medir su área. La salida
del amplificador de potencia y la calibración física siguen separadas según
`fpga-fidelity-scope.md`. El menú real, la integración de máquina y las fases
de placa permanecen fuera de esta etapa.
