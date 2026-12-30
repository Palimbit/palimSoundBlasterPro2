# Reparto izquierda/derecha del sonido digitalizado

19 de noviembre de 2026; revisado el 9 de diciembre de 2026. `rtl/card/sb_pro_stereo.sv`
es un modelo **de comportamiento**. No hay esquema ni medidas que digan qué
señal alterna los canales en la tarjeta real ni cuándo se reinicia.

## Lo documentado por Creative

| Hecho | Fuente |
|---|---|
| El estéreo se activa con el bit 1 del registro 0Eh del mezclador | guía de Creative, p. 4-9 |
| El CT1345 tiene un conmutador que alterna los bytes de voz entre los canales; «el primer byte se dirige al canal izquierdo» | guía de Creative, p. 4-7 |
| Procedimiento: poner el bit estéreo; enviar un byte de silencio (80h) por DMA de un solo ciclo (14h); esperar la IRQ; fijar la constante de tiempo; desactivar el filtro de salida (0Eh, bit 5); tamaño de bloque (48h); arrancar en alta velocidad (91h) | guía de Creative, pp. 3-21 a 3-23 |

Además, la lectura y ejecución del firmware 3.02 muestra que el DSP no tiene
código de estéreo: pide un byte por DMA y lo escribe en el DAC.

## Lecturas de este modelo

1. **Qué alterna los canales** (lectura mínima, desconocida; issue #15): el
   pulso de petición de DMA que el DSP genera por muestra (T1). Es lo único
   que el firmware produce una vez por muestra.
2. **Cuándo se reinicia** (lectura mínima, desconocida; issue #15): cuando el
   PC escribe el registro 0Eh o reinicia el mezclador, y en el reset de la
   máquina. No se reinicia con el reset del DSP ni entre bloques. La única
   justificación es el procedimiento de Creative: escribe 0Eh para quitar el
   filtro después del byte de silencio y antes del bloque, de modo que con
   este reinicio el primer byte del bloque va a la izquierda, como dice la
   guía.
3. **Qué canal va primero** (documentado por Creative; issue #16): tras un
   reinicio, el primer byte va a la izquierda. Es el valor por defecto
   (`first_left=1`, parámetro `STEREO_FIRST_LEFT=1` de la tarjeta). El orden
   contrario (primer byte a la derecha) se conserva como parámetro para una
   futura opción de menú.
4. **Un número impar de bytes** deja los canales cambiados hasta el siguiente
   reinicio. Es consecuencia de las lecturas 1 y 2, no un dato documentado.
5. **En mono** los dos canales siguen el dato del DAC.

Detalle de implementación: el dato se toma cuando cambia el puerto del DAC y
de nuevo 4 µs después de que el DSP recoja el byte, para que un byte igual al
anterior, que no produce cambio en el puerto, llegue también a su canal.

## Resultado

Simulación con el microcontrolador de la tarjeta (cableado Pro 2), el banco de
registros del mezclador y el firmware 3.02 real, siguiendo el procedimiento
completo de Creative.

```text
python tools/test_pro_stereo.py --output build/pro-stereo-r4 --firmware work/firmware-local/ct1341_v302.hex --negative-controls
PASS PRO STEREO firmware=3.2 clock=50000000 checks=97
REJECTED no-restart: filter write restarts the switch
REJECTED no-settle: equal byte reaches its channel
REJECTED no-advance: R0 on the right, left holds
REJECTED wrong-first: silent byte went to the left channel
```

Comprueba: mono; el byte de silencio en la izquierda; el reinicio al quitar
el filtro; ocho bytes alternados en alta velocidad (91h) empezando por la
izquierda, incluidos dos iguales al anterior; reinicio al escribir 0Eh; el
orden contrario (`first_left=0`); un bloque impar deja los canales cambiados
hasta el siguiente reinicio; y vuelta a mono con el reset del mezclador.

La prueba demuestra que el módulo cumple estas lecturas con el firmware real.
**No demuestra que sean las de la tarjeta.**

## Síntesis

Quartus Prime 21.1.0 Lite, solo Analysis & Synthesis, módulo aislado
(`synth/pro_mixer_area.tcl <destino> sb_pro_stereo`). El cambio de orden por
defecto no toca la lógica del módulo.

| Destino | Lógica | Registros |
|---|---|---|
| Cyclone V (5CSEBA6U23I7) | 31 ALM estimados, 54 ALUT | 35 |
| Cyclone IV E (EP4CE55F23C8) | 67 elementos lógicos | 35 |

## Cambios de apoyo

- `sb_card_mcu` expone `sample_request` (T1) y `byte_taken`.
- `sb_pro_mixer` expone `output_write_pulse`.

## Lo que falta o puede estar mal

- Las lecturas 1 y 2 (issue #15) y el orden (issue #16). Solo una tarjeta
  real o un esquema las resuelven.
- El DAC directo (10h) en estéreo no avanza el reparto, porque no hay pulso
  de DMA; no se sabe qué hace la tarjeta.
- La grabación estéreo sigue sin reparto de canales de entrada.
