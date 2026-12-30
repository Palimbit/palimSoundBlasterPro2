# DSP 3.02: patillas que usa el firmware

18 de noviembre de 2026. Lectura del desensamblado publicado del firmware 3.02
(ver [material disponible](research.md)). No se ensambló ni se ejecutó nada.
La columna de la derecha es el RTL de la tarjeta 2.0 de este repositorio
(`rtl/card/sb_card_mcu.sv`, `rtl/card/sb_card_bridge.sv`), no el fuente del
firmware 2.02.

## Observado

| Patilla | Uso en 3.02 | Tarjeta 2.0 |
|---|---|---|
| P0 con RD/WR (MOVX) | byte hacia y desde el PC o el DMA | igual |
| P1 | dato del DAC; con P2.4 a 0 se lee como entrada | solo DAC |
| P2.0 | silencio del altavoz (0 = encendido); D8h lo relee | igual |
| P2.2 | salida: a 1 con ACh..AFh; a 0 con A8h..ABh y en arranque frío | sin uso |
| P2.3 | salida: A8h..AFh le dan un pulso a 0 y la dejan a 1; A0h..A7h la dejan a 0; a 0 en arranque frío | sin uso |
| P2.4 | salida: pulso a 0 alrededor de cada lectura de P1 en grabación | sin uso |
| P2.5 | sin uso | entrada del comparador del ADC |
| P2.6 | entrada: dato pendiente de leer por el PC | igual |
| P2.7 | entrada: dato disponible del PC | igual |
| INT0 (P3.2) | salida: pulso de petición de IRQ | igual |
| INT1 (P3.3) | salida: ocupado | igual |
| T0 (P3.4) | salida: 0 habilita el DMA | igual |
| T1 (P3.5) | salida: pulso de petición de DMA por muestra | igual |
| RXD/TXD | MIDI a 31.250 baudios | igual |

- Las constantes de tiempo y el MIDI cuadran con un reloj de 12 MHz.
- Grabación: el firmware pone P1 a FFh, baja P2.4, lee P1 y sube P2.4. No hay
  aproximaciones sucesivas.
- Reproducción: pide un byte por DMA (pulso en T1) y lo escribe en P1. No hay
  código de estéreo de salida.
- Alta velocidad (9xh): el temporizador 0 atiende cada muestra sin pasar por
  el despacho de comandos. Un reset en ese modo vuelve por arranque templado y
  conserva el estado.
- El firmware no accede al mezclador.
- Grupos 6, B y C: con el DMA parado se ignoran. Con el DMA en marcha entran
  en la misma rutina que el grupo A y mueven P2.3 y P2.2 según sus bits 3 y 2.
  (La etiqueta `cmdg_invalid` del desensamblado es en realidad la rama que
  baja P2.2 dentro del grupo A.)
- Grupo E: E8h, E4h, E2h, E1h y, para el resto, E0h. No hay rama para E3h, que
  por el orden de las comprobaciones cae en la de E2h.
- Versión almacenada: 3.02.

## Inferencias, sin comprobar

- La parte del CT1336 que atiende al DSP equivale a la lógica de la 2.0.
- P2.4 habilita la salida de un ADC externo con el dato ya convertido.
- P2.3 selecciona grabación estéreo y su pulso a 0 reinicia el canal.
- El reparto izquierda/derecha de salida lo alterna la placa con algo que el
  firmware genera por muestra; candidatos: el pulso de T1 o el ciclo de DMA.

## Sin respuesta

- Función de P2.2.
- Reloj y condición de reinicio del reparto de canales de salida.
- Interior del CT1345: curva de volumen, filtros, y si contiene DAC y ADC.
