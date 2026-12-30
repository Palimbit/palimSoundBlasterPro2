# FM de la Pro 2: OPL2 (desviación temporal)

9 de diciembre de 2026. **Desviación declarada (issue #10):** la CT1600 lleva
un YMF262 (OPL3); esta tarjeta lleva de momento un YM3812 (OPL2), el núcleo
JTOPL2 de Jose Tejada Gomez. Es temporal: el bloque OPL3 aislado
([FM OPL3](opl3.md)) sigue en el repositorio, fuera de la tarjeta. Simulación y
síntesis; **no hay comparación con un YM3812 real ni con otra implementación**.

Consecuencias para el software: la detección por el estado de 388h da 06h
(OPL2), no 00h (OPL3); no hay segundo banco de registros ni salida estéreo de
FM. El FM es mono y entra por igual en los dos canales de la mezcla.

## Dependencia

| | |
|---|---|
| Origen | [jotego/jtopl](https://github.com/jotego/jtopl), revisión `7ac0c819ad274e208206f2acccbbde80aa06ed1a` |
| Autor | Jose Tejada Gomez (Jotego) |
| Licencia | GPL-3.0-or-later, con aviso en cada fichero; `rtl/jtopl/LICENSE` |
| Ficheros | `rtl/jtopl/jtopl*.v` y `LICENSE`, sin cambios |
| Se instancia | `jtopl2` (`OPL_TYPE=2`) |
| Procedencia | la misma copia fijada, con los mismos hashes, que `Palimbit/palimM396F-dev` (`rtl/jtopl`, commit `76c44ec`) |
| Registro | [config/jtopl2-dependency.json](../../config/jtopl2-dependency.json): SHA-256 de cada fichero |

A diferencia del OPL2 y el OPL3 de Greg Taylor, JTOPL2 se incluye en el
repositorio, sin modificar; la prueba de la tarjeta comprueba cada fichero
contra su hash antes de compilar.

## Adaptador

`rtl/opl/sb_pro_opl2.sv` (GPL-3.0-or-later, propio):

| | Qué hace | Base |
|---|---|---|
| Puertos | 388h..38Bh, base+0..base+3, base+8 y base+9 | mapa de la Pro 2, guía de Creative |
| Línea de dirección | el chip recibe solo A0 (bit 0 del puerto) | el YM3812 tiene una sola entrada de dirección, A0 (hoja de datos de Yamaha) |
| Base+2/3 y 38Ah/38Bh | llegan al mismo chip que base+0/1 y 388h/389h | lectura mínima: consecuencia de lo anterior; desconocido en una tarjeta real con OPL2 en este mapa (issue #10) |
| Lectura con A0=0 | registro de estado: bit 7 IRQ, bits 6 y 5 temporizadores, bits 4..0 = 00110b | YM3812; el 06h de los bits bajos lo da el núcleo |
| Lectura con A0=1 | FFh | lectura mínima, desconocida (issue #10) |
| Reloj del chip | 3,579545 MHz (315/88 MHz) como habilitación de reloj sobre `CLOCK_HZ` (múltiplo de 1 kHz) | |
| Escritura | se guarda hasta el siguiente ciclo del chip y se entrega entonces; dos escrituras en menos de un ciclo del chip (unos 280 ns) se pisan. El software respeta las esperas del YM3812 (3,3 µs tras la dirección, 23 µs tras el dato) | |
| Reset | ocho ciclos del chip tras el reset de la máquina o al activar la tarjeta | |
| Salida | `pcm`, 16 bits con signo, retenida entre muestras del núcleo | frecuencia nominal del YM3812: 3,579545 MHz / 72; no se mide en la prueba |

Los temporizadores y sus banderas son los del núcleo; ya no se usa
`pcs86_adlib_timers` en la tarjeta Pro 2.

## Resultado

La prueba de la tarjeta completa ([tarjeta](card.md)) cubre el FM:

- estado 06h en reposo en 388h, 38Ah, base+0, base+2 y base+8; FFh en 389h y
  base+9;
- la detección habitual por temporizador por 388h/389h, por 38Ah/38Bh, por
  base+2/base+3 y por base+8/base+9;
- una nota en los dos canales por igual, el nivel FM del mezclador por canal,
  la suma con la voz, el nivel general y el silencio tras soltar la nota.

Controles negativos propios: `fm-one-side` (FM solo a la izquierda) y
`fm-a1-decoded` (decodificar A1 y dejar 38Ah sin estado).

La prueba mide actividad, niveles y puertos. **No valida el timbre, las
envolventes ni la afinación** contra un YM3812.

## Lo que falta

- Volver al OPL3 de la CT1600 (issue #10).
- Confirmar con una tarjeta real qué ve el software en base+2/3, 38Ah/38Bh y
  en una lectura con A0=1.
