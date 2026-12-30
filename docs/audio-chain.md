# Cadena local de audio hasta PCM

20 de octubre de 2026. `sb_audio_chain` compone las tres ramas de audio, suma
por índice, red común de volumen/acoplamiento, reducción FIR y PCM16. Es una
composición propia independiente de una máquina. El banco conectado utiliza
JT8051 y ambos firmwares locales, OPL2 externo sólo en lectura y dos CMS
fijados. No modifica las tarjetas, selector de perfiles ni referencias anteriores.

## Orden y unidades

```text
P1/P2.0 → DAC/filtro/mute/mezcla DSP ┐
OPL Q28 → carga y mezcla OPL       ├→ suma Q28 por tag a 1,536 MHz
CMS Q28 → RC y mezcla CMS L/R      ┘
  → C42/R4/C36 + potenciómetro cargado + C1/entrada incremental
  → selección a 192/384 kHz → FIR a 48/96 kHz → PCM16
```

Las tres ramas ya incluyen su ganancia y polo de mezcla. No se aplica después
el mezclador completo ni el antiguo bloque DAC/volumen que volvería a introducir
esos elementos. La red común se deriva de los estados C42/C36/C1 y de la entrada
desde el mezclador de `dac_volume_model.py`. Supone R4=10 kΩ, C42=10 µF,
C36=1 nF, potenciómetro nominal de 10 kΩ y C1=10 µF con entrada típica de 30 kΩ.
Conserva las cargas y la relación entre cursor y salida, incluida su cola con
volumen cero. No modela la etapa de potencia ni su polarización.

Los ajustes son fracciones de resistencia inferior del potenciómetro:
0, 1/4, 1/2 y 1. **No son ángulos del mando ni ganancias digitales de esos
porcentajes.** El ajuste se captura con cada muestra rápida aceptada. Los
cambios de control se definen en esa rejilla; no se emulan contactos o ruido
mecánico. Los estados se conservan al cambiarlo.

`sb_audio_fine_sources.sv` contiene variantes generadas de los tres bloques
propios anteriores que publican todos sus cierres de 1,536 MHz. Cambian el
contrato de publicación, no los coeficientes ni MAC de las ramas. El generador
comprueba los hashes de los originales; los originales medidos permanecen
intactos. No se copia el HDL externo OPL.

La rama DSP sigue separando cada evento de código/mute. OPL/CMS conservan las
medias rápidas y sus aproximaciones ya documentadas. La nueva red común recibe
los extremos de cada intervalo y usa **interpolación lineal** entre ellos,
con la exponencial exacta del sistema para esa entrada. No afirma conocer
la forma continua exacta entre muestras del generador ni elimina las
aproximaciones previas del front-end.

Cada canal mantiene tres estados de 40 bits Q36, ocho bits de guarda respecto
a Q28, y coeficientes Q36. Cuatro multiplicadores compartidos entre filas
resuelven dos términos por canal/ciclo. Se confirma el resultado trece ciclos
después de aceptarlo; el intervalo mínimo de entrada es de dieciocho ciclos.
Se detectan saturación intermedia, tags incorrectos y peticiones mientras
está ocupado. Las duraciones racionales 32/33 y 18/19 ciclos se seleccionan
por el instante representado, independientemente del retardo de procesamiento.

## Reducción de tasa y tiempos

Sólo después de la red común se selecciona uno de cada cuatro u ocho cierres.
El FIR y el normalizador son los módulos anteriores **sin modificar**. Las
relaciones son 192→48 (D4), 192→96 (D2), 384→48 (D8) y 384→96 (D4).
El FIR de 48D+1 coeficientes tiene retardo de grupo de **24 muestras de salida**.
En 48 kHz conserva su banda especificada hasta 18 kHz; no se promete plana
hasta 20 kHz. En 96 kHz su banda especificada llega a 36 kHz.

`pcm_frame` es el contador de salidas. `pcm_source_tag` identifica el último
cierre rápido usado por el FIR, **no su centro temporal ni el instante de
publicación**. Los primeros resultados contienen la respuesta de arranque con
historia previa cero. El retardo de grupo debe descontarse al comparar fases.
En los recorridos nativos, la publicación PCM ocurre 48D+45 ciclos después
del cierre indicado por ese tag; este coste computacional es distinto del
retardo de grupo del filtro.

La salida no tiene backpressure y el consumidor debe aceptar todo el caudal.
`fault` conserva errores de protocolo/capacidad; `intermediate_clip` conserva
recortes de los bloques Q28/Q36 y FIR. `pcm_clipped` corresponde a la muestra
PCM válida. La escala por defecto es ±4 V equivalentes, una referencia de
ingeniería configurable, sin calibración física OPL/CMS.

Reset/deshabilitación cancela los trabajos y reinicia contadores/estados. La
RAM FIR no se borra: su contador de historia enmascara lo anterior. El reset
de puerto DSP no reinicia esta época de audio ni las otras fuentes. Se
mantiene un único reloj síncrono; no se añade CDC ni interfaz de plataforma.

## Qué comprueban los ensayos

La matriz de la red común se contrasta para los dos relojes, todas las
duraciones y cuatro ajustes con una solución modal independiente. El mayor
desacuerdo es 1,09e−15. En rejilla uniforme ideal de 1,536 MHz, la interpolación
de entrada difiere de la impedancia analógica en menos de 0,004 dB y 0,000020°
entre 20 Hz y 18 kHz, para ajustes no nulos. Es una caracterización de esa
etapa y reconstrucción, **no un error global de tarjeta ni una cota de alias**.

La batería nativa cubre ambos firmwares, ambos relojes, ambas rejillas y
ambas salidas PCM. Comprueba cada tramo DSP, cada media OPL/CMS, contribución,
suma, estado de salida, selección de tasa, FIR y palabra PCM contra modelos
independientes del calendario RTL. Incluye DAC directo, 128 bytes DMA por
recorrido comprobados contra P1, cambios de volumen, mute y reset DSP.
Tres negativos alteran la interpolación, borran un condensador o duplican
la escala PCM. Los recuentos y errores finales están en `audio-chain-validation.json`.

Un banco de cuatro estados sin firmware comprueba las dos polaridades de
saturación PCM, igualdad estéreo con fuentes iguales, cancelación simultánea
de cálculos, reinicio con historia FIR antigua y salida cero, tags incorrectos
y petición con la red común ocupada. Se repite la regresión original con sus
negativos. La calibración física y la dinámica real del transistor siguen
fuera de estos modelos ideales.

El banco de cuatro estados encontró un operando antiguo después de reiniciar
la red común: una función combinacional leía estados globales sin exponerlos
como argumentos. Se sustituyó por multiplexores con todas sus dependencias
explícitas. Las dos polaridades y el reinicio pasan después de ese cambio,
también con historia RAM antigua. Los resultados autoritativos son las
carpetas `audio-chain-final`, `audio-chain-contract-final` y
`audio-chain-area-final`; los sondeos anteriores son diagnósticos y no se
mezclan con las fuentes corregidas. Los guardas de hashes rechazan las
ejecuciones iniciadas con otra revisión.

## Área y reproducción

Se sintetiza **la composición propia completa**, incluidas ramas, red común,
FIR y normalizador, a 384→48 kHz, para los dos relojes y ambas familias. No
incluye MCU/ROM, motores nativos OPL/CMS, ISA ni máquina. Las otras relaciones
se simulan pero no se extrapola su área. Es Analysis & Synthesis sin fitting,
Fmax, cierre temporal o placa.

| Familia / reloj | Lógica | Registros | Multiplicadores | RAM FIR |
|---|---:|---:|---:|---:|
| Cyclone V / 50 MHz | 4.556 ALM estimadas | 4.269 | 35 DSP | 32.768 bits |
| Cyclone V / 28,125 MHz | 4.377 ALM estimadas | 4.269 | 35 DSP | 32.768 bits |
| Cyclone IV E / 50 MHz | 14.320 LE | 4.265 | 116 elementos de 9 bits | 32.768 bits |
| Cyclone IV E / 28,125 MHz | 13.707 LE | 4.265 | 116 elementos de 9 bits | 32.768 bits |

Se comprueba además la configuración de ambas RAM FIR de 512×32 contra el
contrato ya ensayado con `altsyncram`: lectura síncrona y salida sin registro
adicional. No se acepta el aviso 276027. Eso no es simulación completa post-map
ni validación temporal del conjunto.

```powershell
python -X utf8 tools/prepare_audio_fine.py
python -X utf8 tools/audio_output_model.py
python -X utf8 tools/qualify_audio_chain.py --output build/audio-chain-repeat --negative-controls
python -X utf8 tools/qualify_audio_chain_contract.py --output build/audio-chain-contract-repeat
python -X utf8 tools/synthesize_audio_chain.py --output build/audio-chain-area-repeat
python -X utf8 tools/simulate.py --output build/hdl-audio-chain-repeat --negative-controls
python -X utf8 tools/package_audio_chain.py
```

Los runners necesitan carpetas nuevas y las dependencias locales identificadas.
El empaquetador entrega las ejecuciones registradas. Los hashes se guardan
antes de compilar y se comprueban al finalizar. Las ROM sólo se ejecutan en
la simulación aislada autorizada; se excluyen bytes de firmware/microcódigo,
referencias, herramientas y bitstreams. Los bloques propios son MIT y el banco
MCU/OPL/CMS GPL-3.0-or-later, con dependencias sin modificar.

Quedan la calibración absoluta/relativa y controles físicos, la caracterización
global de audio y los casos de periféricos de `project-status.md`. La selección
real de plataforma, integración de máquina, fitting y placa siguen fuera de
esta etapa. El resultado es PCM del punto incremental anterior a potencia,
no una reproducción certificada del conector S1 posterior al TEA2025B.
