# Preparación de SoundBlaster como submódulo — 27 de octubre de 2026

## Objetivo e inputs

Importar el PCM compacto ya probado en MiSTer y preparar las fuentes para
`Palimbit/SoundBlaster`, sin modificar la estable. Rama dedicada
a la preparación del submódulo en el proyecto de sonido, base
`4de1a803a269d5d122ffbcbc9c328ec4b6ab5c29`. La rama anterior,
la de integración en MiSTer, se conserva en esa base.

El checkout donante de OlivettiPCS86 (core MiSTer) se consultó en
`67dc15c9dde9c3bbabec7798d1421cd641ebf447`, rama `feature/pvga-submodule`.
Sus dos módulos, dos bancos, herramienta de staging y evidencia se identifican
en [procedencia](../compact-pcm-provenance.json). Las fuentes compactas y el
ajuste de tonos proceden de `49ba3189dc6f9819de251aaa0f8ae1b090c6faa1`.
El checkout y sus builds se mantuvieron en lectura. No hubo investigación de
otra máquina, entrada de assets ni sincronización de la biblioteca canónica.

## Acciones y resultado observado

Se neutralizaron los nombres de los módulos MIT, conservando ecuaciones,
filtros, FIR y atribución. `COMPACT_PCM` selecciona una sola salida al compilar;
el genérico preserva su valor anterior por defecto. El adaptador MiSTer usa
PCM compacto, sincroniza volumen y lo aplica antes de la saturación, sin
repetir la atenuación. Se conservan OPL compartido y PC Speaker independiente.

El exportador separa 26 fuentes del perfil genérico —incluido JT8051 externo—
y 35 del perfil MiSTer con sus dependencias abiertas identificadas. No añade
el core anfitrión, BIOS o firmware al repositorio. Genera un QIP y un manifiesto
para el checkout consumidor; no depende de una ruta fija del ordenador original.

Pasan los tests de límite PCM a 48/96 kHz, once estímulos de cadena completa a
48 kHz, nivel frente al donante y tres mutaciones de conversión. Pasan también
el ensayo nativo con ambos firmwares, cuatro mutaciones del adaptador, DMA con
el 8237 real y la regresión del prototipo con controles negativos. Los hashes
de los 22 archivos analógicos retenidos coinciden con la evidencia de entrada.

Quartus 21.1 completa síntesis aislada del audio y de la tarjeta compacta en
Cyclone V y Cyclone IV E. En Cyclone V la tarjeta usa 5.934 registros,
98.304 bits RAM y 20 DSP; el mapeo no informa ALM final. En Cyclone IV E
informa 19.636 LE, 5.925 registros, 98.304 bits RAM y 49 elementos de
multiplicador de 9 bits. No son unidades intercambiables ni fitting del core.

Una extracción limpia del índice Git, sin directorios privados, exporta ambos
perfiles, elabora ambas opciones del genérico y pasa el límite PCM a ambas
tasas. Quartus lee los QIP generados en rutas con espacios. El
[recibo de validación](../submodule-validation.json) identifica los resultados.

## Límites y siguiente paso

No se generó ni se subió un RBF nuevo a la placa. Las medidas anteriores de
fitting/temporización y la buena escucha comunicada por el propietario se
conservan como evidencia del donante, sin convertirlas en validación física
de este commit. No se incluyeron BIOS, DSP firmware, microcódigo generado ni
bitstreams en el índice ni en el historial que se publica.

La publicación inicial entrega el commit fijo del repositorio de sonido.
El propietario del core consumidor puede añadir su gitlink a ese SHA y
validar su composición completa en una rama propia; esta sesión no modifica
ese core ni reemplaza su versión estable.
