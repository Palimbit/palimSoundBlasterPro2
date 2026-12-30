# ADPCM entre bloques y modo high-speed

Esta etapa conserva el RTL de producción y añade `tests/sb_streams_tb.sv`
(GPL-3.0-or-later) y las herramientas propias de ejecución/empaquetado (MIT).
Se ejecutan las mismas ROM privadas Creative 2.02 y Anchor 2.01 sobre el mismo
JT8051 fijado, a 50 MHz y 28,125 MHz. Las observaciones de muestras se separan
de las comprobaciones del protocolo: completar el ensayo no certifica que la
reproducción entre bloques sea equivalente ni fiel al chip físico.

La investigación posterior de `adpcm-cause.md` reproduce todas estas muestras
con un segundo 8051 y aísla la divergencia Creative/Anchor mediante el contador
del firmware. Este documento conserva las observaciones de la batería RTL;
el contraste físico de tiempos sigue pendiente.

## Resultado de la comparación ADPCM

El estímulo completo tiene 18 bytes: referencia 80h y 17 bytes comprimidos
originales, publicados en `streams-evidence/cases.json`. Se reproduce en un
bloque, en dos bloques de nueve bytes iniciados por separado sin nueva
referencia, con la longitud siguiente encolada durante el primer bloque y
en auto-init de nueve bytes seguido de DAh durante el segundo bloque.
Los cuatro recorridos reciben exactamente los mismos bytes DMA, en orden.

| Formato y firmware | Bloque continuo | Dos bloques separados | Siguiente bloque encolado | Auto-init y DAh |
|---|---:|---:|---:|---:|
| 4 bits, Creative 2.02 | 35 | 36 | 34 | 34 |
| 4 bits, Anchor 2.01 | 35 | 34 | 34 | 34 |
| 2,6 bits, ambos | 52 | 51 | 51 | 51 |
| 2 bits, ambos | 69 | 68 | 68 | 68 |

Estos números son **escrituras efectivas de DAC**, incluidas repeticiones y
la referencia inicial. El registro de byte DMA y de cada escritura se
conserva en los CSV. Los resultados se repiten a ambos relojes. Los bytes
entregados no cambian; cambian el número y la secuencia de muestras de salida.

En particular, la continuación separada de 4 bits distingue Creative de
Anchor. Esto limita expresamente la conclusión de la etapa anterior:
coincidían en los diez estímulos de un solo bloque de `fidelity.md`, pero
**no son intercambiables en todos los modos ensayados**.

La [guía de Creative](https://www.phatcode.net/res/243/files/sbhwpg.pdf),
capítulos 3 y 6, prescribe iniciar ADPCM con referencia y continuar sin ella;
documenta también el bloque siguiente y la salida de auto-init. La comparación
de muestras aquí es una prueba diferencial de continuidad, sin oráculo de
silicio. La inspección local de las rutas de inicialización y precarga de los
desensamblados ayuda a localizar las diferencias, pero no basta para atribuir
todo el comportamiento observado al hardware original. No se modifica ROM
ni RTL para forzar que desaparezcan esas diferencias.

## High-speed y DMA tardío

Se prueban cuatro recorridos por combinación de firmware/reloj:

- 91h: bloque único de 16 bytes; busy durante la transferencia, una IRQ,
  retorno a comandos y respuesta E0 después de terminar.
- 90h: dos bloques de cuatro bytes, IRQ por bloque y busy entre bloques.
  Se detiene mediante reset DSP con la siguiente petición DMA pendiente.
- Tras ese reset: respuesta AA, altavoz activo consultado mediante D8h y
  byte de prueba 5Ah conservado mediante E8h. Se reproduce con 91h sin
  reprogramar D1h, 40h ni 48h: deben conservarse longitud de cuatro bytes y
  constante de tiempo. Un reset posterior fuera de high-speed deja el
  altavoz desactivado, proporcionando un contraste observable.
- Otro bloque 91h de ocho bytes retrasa la cuarta concesión DMA 80 µs:
  DRQ debe mantenerse, no puede aparecer una muestra antes de recibir el
  dato y todos los bytes deben reproducirse en orden.

La guía distingue salida automática en high-speed de bloque único y reset
para salir del auto-init rápido; ese reset conserva parámetros. Se usa
TC=233, período nominal 23 µs, y se mide la salida. Esto no certifica la
frecuencia máxima del hardware. La comprobación de retención exige que los
intervalos del bloque retomado sigan por debajo de 50 µs, además de conservar
su longitud y orden; no impone tiempos de silicio aún desconocidos.

## Qué se aprueba y qué sigue abierto

Se completaron 64 recorridos de simulación: 48 ADPCM y 16 high-speed. Pasan
las comprobaciones de host preparado, peticiones/concesiones DMA, buzones,
IRQ por bloque y fin de reproducción. Pasan el orden PCM, el bloqueo de
comandos durante high-speed, el reset especial y DMA tardío. Las 36
comparaciones de ADPCM dividido frente al continuo presentan diferencias;
se publican como discrepancias, **no como conformidad ADPCM aprobada**.

Las 32 comparaciones de muestras entre relojes coinciden. Entre firmwares
coinciden todos los casos salvo la continuación separada de 4 bits, que
difiere a ambos relojes. Aún no hay comparación con una tarjeta física o
un segundo modelo 8051 independiente que determine la fidelidad de esas
diferencias.

Hay dos controles negativos: una variante local del wrapper que borra IRAM
también durante reset DSP debe fallar al comprobar el altavoz conservado;
una muestra PCM corrompida en una copia de la traza retomada debe ser
rechazada por el comparador. La primera ejecuta RTL mutado sólo en build;
la segunda prueba el comparador y no implica otra simulación.

## Reproducción y entrega

```powershell
python tools/qualify_streams.py --output build/bloques-nuevo --creative RUTA/sbv202.hex --negative-controls
python tools/package_streams.py --results build/bloques-nuevo
```

Se requieren las dependencias preparadas de la etapa MCU. No se incluyen
ROM, ejecutables ni microcódigo generado. Se conservan los hashes del RTL,
JT8051, generador preparado, herramientas propias, estímulos y trazas.
`streams-validation.json` y `streams-evidence/` son la evidencia de esta etapa.
El empaquetador recalcula las comparaciones desde los CSV, incluidas las
discrepancias, y verifica la referencia y el RTL de las síntesis anteriores.
Ese RTL no ha cambiado; no se repiten síntesis ni pruebas funcionales ajenas
a la ampliación. Los resultados anteriores conservan su alcance y sus hashes.

Quedan por contrastar estas anomalías con hardware/otro modelo 8051,
ampliar velocidades, longitudes límite y comandos recibidos en cada fase de
DMA. Captura, MIDI, respuesta analógica y la integración real de menú, bus,
8237/PIC y audio siguen pendientes. OlivettiPCS86, las ROM originales y las placas
permanecen sin cambios.
