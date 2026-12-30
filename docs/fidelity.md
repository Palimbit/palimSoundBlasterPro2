# Validación ADPCM y trazas de control

Esta etapa amplía la validación de la MCU sin cambiar el RTL de producción.
`tools/qualify_fidelity.py` ejecuta Creative 2.02 y Anchor 2.01 a 50 MHz y
28,125 MHz. Su resultado distingue comprobaciones aprobadas, comparaciones
entre implementaciones y diferencias observadas frente a otro programa.
No acredita fidelidad temporal contra un chip físico.

La continuación en `streams.md` amplía ADPCM entre bloques y high-speed.
Encuentra diferencias que limitan la equivalencia Creative/Anchor observada
en los diez estímulos de un solo bloque de esta etapa; sus resultados se
conservan por separado en `streams-validation.json`.

## Resultado observado

Las cuatro combinaciones aprobaron doce casos cada una: 40 casos ADPCM y
8 de control PCM en total. Se registraron 9.086 muestras ADPCM por combinación,
36.344 en total. Creative y Anchor coinciden muestra a muestra en los diez
estímulos; cada firmware conserva su secuencia al cambiar de reloj. Ambos
controles negativos detectaron las alteraciones previstas.

El vector aritmético corto coincide también con FFmpeg. Las nueve secuencias
largas difieren: por ejemplo, con referencia 128, hay 361 muestras distintas
de 673 en 4 bits, 783 de 1.009 en 2,6 bits y 1.112 de 1.345 en 2 bits.
Los índices y primeros valores se conservan en el JSON, sin usar estas
diferencias para aprobar ni rechazar fidelidad de silicio.

Las muestras iguales no implican tiempos iguales. A 50 MHz, la respuesta AA
sondeada tarda 59,68 microsegundos desde liberar reset en Creative y 55,68 en
Anchor. Para el caso 4 bits/referencia 128, los intervalos entre escrituras
decodificadas abarcan 78–123 microsegundos en Creative y 85–115 en Anchor.
Son observaciones de esta simulación con período nominal de 100 microsegundos;
no demuestran el error temporal de ninguno de los firmwares frente al chip.

## Estímulos y comprobaciones

El banco `tests/sb_fidelity_tb.sv` reproduce diez casos ADPCM por combinación
de firmware/reloj, más dos casos PCM de control. Los datos son sintéticos y
se publican en `fidelity-evidence/cases.json`; no proceden de música ni ROM.

- ADPCM de 4 bits (75h), 2,6 bits (77h) y 2 bits (17h), con referencia DMA.
- Por formato: referencias 128, 0 y 255; todos los valores posibles del byte
  comprimido en orden ascendente, seguidos por repeticiones que ejercitan
  crecimiento/reducción del paso y límites de amplitud.
- Un vector corto de 4 bits, calculado a mano: referencia 128, bytes 12h y
  34h, salida esperada 128, 129, 131, 134, 138. En estos cuatro códigos no
  cambia el paso inicial. Es una comprobación limitada de orden y aritmética,
  no un oráculo independiente completo del algoritmo.
- Longitud en bytes comprimidos, incluida la referencia: N-1. Se comprueban
  exactamente 1+(N-1)*2, *3 o *4 escrituras de DAC según el formato.
- DMA solicitado antes de cada concesión, ausencia de IRQ prematura, IRQ
  final retenida, reconocimiento por base+0Eh y ausencia de sobreescrituras.
- D0h antes de la primera transferencia PCM: un milisegundo sin transferir;
  D4h debe completar cuatro bytes en orden.
- DAh tras el primer byte de un bloque auto-init de cuatro bytes: debe
  terminar ese bloque y permanecer sin DMA ni IRQ después del reconocimiento.

La [guía original de Creative](https://www.phatcode.net/res/243/files/sbhwpg.pdf)
documenta los comandos, longitud comprimida, referencia y política de
pausa/salida. No proporciona aquí un oráculo exhaustivo de muestras ni una
captura del DSP de silicio que pueda certificar los tiempos.

## Comparación independiente

Se genera un archivo VOC para cada estímulo y se decodifica con FFmpeg ya
instalado. No se copia su implementación al proyecto. Se registran versión y
SHA-256 del ejecutable: build `2023-03-02-git-814178f926`, de gyan.dev. Las
salidas se normalizan con `s16/128+128` para comparar unidades del DAC de
8 bits; no se redondean ni se ajustan para ocultar discrepancias.

La [documentación del código de FFmpeg](https://www.ffmpeg.org/doxygen/8.1/adpcm_8c_source.html)
ayuda a interpretar su escala y tratamiento SBPro. Esa documentación es de
otra revisión: la evidencia ejecutada es el binario identificado por su hash.
FFmpeg sirve de comparación de software independiente, **no de autoridad
sobre el comportamiento del DSP 2.02**. Se conservan las diferencias y su
primer índice; una discrepancia no se convierte automáticamente en un fallo
de la MCU ni en un fallo confirmado de FFmpeg.

## Trazas y controles negativos

Cada CSV registra caso, evento, ciclo del sistema, pulsos del oscilador de
12 MHz y valor. Incluye comandos host, cambios busy/DRQ/IRQ, concesiones DMA,
reset/liberación/AA y cada escritura efectiva del puerto DAC. El observador
lee las señales internas SFR del JT8051 fijado, sin modificarlo.

Se cuentan también escrituras que repiten el valor anterior: `pcm_valid`
indica cambios y por sí solo no permite contar muestras constantes. El
observador no altera esa interfaz de producción. El mezclador futuro debe
consumir el PCM retenido conforme a su propio reloj de audio.

Los dos controles negativos son:

1. Invertir el orden de los nibbles entregados en DMA: el vector aritmético
   debe rechazar la salida. Es una mutación del estímulo, no una ROM alterada.
2. Eliminar de una traza las muestras consecutivas iguales: el comparador
   debe rechazar la secuencia truncada. Es una prueba del comparador, no una
   ejecución adicional de RTL mutado.

La constante de tiempo es 156: período nominal de 100 microsegundos. Los
intervalos publicados se miden entre escrituras DAC; dependen del camino de
ejecución del firmware, ISR, anfitrión sintético y modelo JT8051. No se impone
un intervalo constante ni se presenta su variación como una medición física.
La primera referencia se escribe durante la preparación y se excluye de la
estadística de intervalos decodificados. La latencia reset-AA incluye el
sondeo del anfitrión; no es una medida exacta del primer flanco data-ready.

## Reproducción y alcance

```powershell
python tools/qualify_fidelity.py --output build/fidelidad-nueva --creative RUTA/sbv202.hex
python tools/package_fidelity.py --results build/fidelidad-nueva
```

Se requieren las herramientas y microcódigo preparados en la etapa MCU y
firmware externo local. `--ffmpeg` permite indicar otro ejecutable, cuya
versión/hash se registrarán y cuyos resultados pueden diferir. Los bancos
privados de ROM, microcódigo generado y archivos VOC/PCM temporales permanecen
en build y no se incluyen en la entrega.

`fidelity-validation.json` contiene los resultados y hashes. Las estimaciones
de área de `profiles-validation.json` siguen correspondiendo al RTL actual;
el empaquetador vuelve a comprobar sus hashes. Al no cambiar RTL no se repite
la síntesis ni se atribuyen nuevas cifras de área o cierre temporal.

Quedan pendientes vectores completos procedentes de hardware independiente,
ADPCM sin referencia/entre bloques, auto-init ADPCM, otras constantes de
tiempo y retrasos DMA, longitudes límite, encadenamiento, high-speed, captura
y MIDI. El HDL por comandos sigue sin ADPCM: esta etapa valida y compara las
dos ROM sobre la implementación MCU, no añade esos comandos al HDL propio.
No modifica el menú OSD, OlivettiPCS86 ni ninguna placa.
