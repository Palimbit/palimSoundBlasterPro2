# Longitudes límite, velocidades y concurrencia de IRQ

`tests/sb_limits_tb.sv` añade una batería sobre JT8051 con las ROM Creative
2.02 y Anchor 2.01 originales, a 50 MHz y 28,125 MHz. No modifica el RTL de
producción ni los firmwares. Conserva las peculiaridades ADPCM identificadas
en `adpcm-cause.md`; esta etapa no introduce compensaciones en el puente.

Resultado completo: 104 casos aprobados, 531.064 bytes DMA y 531.088
escrituras DAC registradas. Las 52 comparaciones entre relojes coinciden y
ambos controles negativos detectan el fallo previsto. Los valores PCM se
comprueban byte a byte; los casos ADPCM mínimos comprueban referencia,
entradas y cuenta, manteniendo su alcance específico.

## Plan reproducible

El plan completo contiene 26 casos por combinación de firmware/reloj:

| Grupo | Casos por combinación |
|---|---:|
| PCM normal 14h: 1, 2, 255, 256, 257 y 65.536 bytes | 6 |
| PCM rápido 91h: 1, 255, 256, 257 y 65.536 bytes | 5 |
| PCM normal: TC 56, 131, 156 y 211, bloques de 16 bytes | 4 |
| PCM rápido: TC 211 y 233, bloques de 16 bytes | 2 |
| DMA tardío: 500 µs normal y 80 µs rápido | 2 |
| Lectura de estado simultánea a nueva IRQ | 1 |
| ADPCM 4/2,6/2 bits: referencia sola y referencia más un byte | 6 |

Los casos largos recorren realmente todos los bytes; no se adelanta el
contador por acceso interno ni se acelera el oscilador de 12 MHz. Las
longitudes límite máximas se prueban en PCM normal y rápido, no en ADPCM
comprimido de 65.536 bytes ni en todas las velocidades.

La [guía de programación de Creative](https://www.phatcode.net/res/243/files/sbhwpg.pdf)
especifica N-1 para las longitudes y el tamaño de bloque, y el uso de 40h para
la constante de tiempo. Se ensaya mono de ocho bits. Los períodos nominales
son 256-TC microsegundos: 200, 125, 100, 45 y 23 µs en los valores elegidos.
Se registran los intervalos observados en simulación, sin presentar estos
valores como certificación del rango analógico o de la frecuencia máxima
del chip. La velocidad nominal solicitada y las escrituras reales de DAC
son conceptos distintos.

## Comprobaciones y observación

La secuencia PCM original utiliza el índice completo del byte y su parte
alta; así una repetición accidental de páginas de 256 bytes no queda oculta
por un patrón que se repita cada página. El observador comprueba cada
escritura efectiva de DAC contra el byte DMA correspondiente. Incluye
valores repetidos y exige que el dato haya sido aceptado antes de aparecer.

Se comprueban cuenta exacta de DMA y muestras, ausencia de IRQ prematura,
desactivación de DMA al terminar, IRQ retenida hasta leer base+0Eh, ausencia
de sobreescritura de buzones y rechazo de una concesión DMA sobrante tras
terminar. En ADPCM mínimo se comprueban la referencia 80h, los bytes
entregados y 1+(N-1)*2, *3 o *4 muestras según formato; no se atribuye a estos
seis casos una validación completa de ADPCM entre bloques.

Los retrasos DMA mantienen la petición pendiente y verifican que el DAC no
publique una muestra especulativa. La espera se convierte a ciclos del
reloj con redondeo hacia arriba, también para 28,125 MHz.

El caso de IRQ localiza el flanco IREQUEST ya generado por la MCU, antes de
que el puente actualice el latch. Emite una lectura de estado en esa misma
actualización. La IRQ nueva debe prevalecer y quedar disponible para una
lectura posterior. Esta prioridad pertenece al contrato del puente; aún no
es una prueba del PIC/CPU anfitrión ni una medición de lógica física.

Los CSV registran cada byte DMA, cada escritura DAC, los flancos de IRQ,
la colisión programada y el inicio/fin del retraso. El resultado conserva
hashes de las secuencias completas y sus intervalos, junto con los hashes
de las fuentes, el núcleo fijado y el microcódigo generado.

## Controles negativos y reproducción

Se debe detectar un anfitrión que envíe N en lugar de N-1: entrega un solo
byte y no obtiene la finalización que esperaba. Un segundo control compila
una copia local del puente que permite al reconocimiento borrar una IRQ
nueva; debe fallar exactamente en la comprobación de la colisión. Ninguna
de estas variantes modifica los archivos RTL originales o las ROM.

```powershell
python tools/qualify_limits.py --output build/limites-nuevo --creative RUTA/sbv202.hex --negative-controls
python tools/package_limits.py --results build/limites-nuevo
```

`--quick` omite exclusivamente los dos casos de 65.536 bytes para desarrollo;
el empaquetador rechaza esos resultados como entrega completa. La entrega
exige los dos firmwares, ambos relojes, los 26 casos y ambos controles
negativos. Los ficheros privados de programa y los ejecutables quedan en
build, fuera del paquete. `limits-validation.json` y `limits-evidence/`
contienen los resultados completos de esta etapa.

El empaquetador verifica también la integridad de la referencia y las
fuentes medidas por las síntesis anteriores. Como el RTL de producción
permanece idéntico, no se repiten síntesis ni se anuncian nuevas cifras
de recursos, ajuste o cierre temporal.

El proveedor DMA de la batería es sintético. La dirección de memoria, las
páginas de 64 KiB y el wrap del 8237, su arbitraje, el PIC y la SDRAM deberán
probarse al integrar el sistema anfitrión. También quedan otras combinaciones
de velocidades/longitudes, bloques máximos ADPCM y captura. OlivettiPCS86 y las
placas permanecen fuera de esta validación aislada.
