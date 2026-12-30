# Qué necesitamos reproducir en una FPGA

19 de octubre de 2026. **Reproducir la tarjeta completa significa conservar sus
funciones y la respuesta de audio elegida; no obliga a sintetizar un modelo
separado por cada componente físico.** Los modelos detallados actuales sirven
como referencias para comprobar una implementación equivalente más económica.
Esta decisión no cambia el RTL ni invalida sus mediciones anteriores.

| Parte de la tarjeta | Necesidad en MiSTer y otras FPGA |
|---|---|
| Decodificación ISA, latches, DMA e IRQ | Conservar protocolo y tiempos observables por el PC. Dentro de un PC en FPGA no hacen falta el conector ni los transceptores físicos de 5 V. |
| DSP/8051 y selección de firmware | Mantener ejecución y diferencias de comportamiento. Las alternativas existentes y la selección en arranque frío siguen vigentes. |
| OPL2 y CMS instalados | Conservar síntesis, relojes y niveles de mezcla. OPL2 sigue siendo el bloque externo existente. |
| DAC y ADC | Representar conversión, escala y comportamiento. No hacen falta esos chips físicos; la captura real necesita un ADC o códec de la plataforma. |
| Filtros, mezcla, mute y volumen | Conservar los efectos relevantes. Se pueden agrupar redes lineales en filtros equivalentes, respetando transitorios y cargas donde importan. |
| TEA2025B, bootstrap y disipación | Entregar potencia eléctrica no es necesario para una salida digital. La respuesta, carga o distorsión de la salida original pueden requerir un modelo equivalente separado. |
| Regulador, desacoplos y ferritas | No se reproducen uno a uno bajo alimentación ideal. Sus efectos sólo se añaden si hay evidencia de que afectan a la respuesta objetivo. |
| Gameport y MIDI | Conservar registros, tiempos y protocolo. Los conectores y adaptadores físicos dependen de la plataforma; un joystick USB se traduce a posiciones y tiempos del gameport. |
| Micrófono, previo y AGC | Necesarios para afirmar fidelidad de la entrada analógica. Pueden quedar fuera de una configuración sin captura física, conservando el protocolo ADC. |

## MiSTer y portabilidad

MiSTer ofrece una interfaz de muestras de audio desde `emu`; la infraestructura
de plataforma gestiona su salida. Esto permite entregar audio digital sin
reconstruir un amplificador de altavoz en el core. La referencia es la
[documentación de la interfaz de audio](https://mister-devel.github.io/MkDocs_MiSTer/developer/emu/#audio).
Los detalles de la interfaz se comprobarán en la versión concreta al portar;
este proyecto todavía no se ha integrado en MiSTer ni en OlivettiPCS86.

MiSTer también dispone de filtros seleccionables para representar respuestas
analógicas. Eso no garantiza que un filtro genérico reproduzca esta tarjeta.
La respuesta propia debe aplicarse una sola vez y distinguirse del volumen y
filtrado adicional del usuario. Véase
[Audio Filters de MiSTer](https://mister-devel.github.io/MkDocs_MiSTer/advanced/audio/).
En otra FPGA cambia el backend físico, no la necesidad de conservar el
comportamiento y definir una escala de salida común.

## Qué significa «salida original» aquí

El PCB y la BOM fijados confirman **S1 OUT después del TEA2025B**, los
condensadores C4/C11 de 470 µF y las ferritas L2/L1. El nodo anterior al TEA
es un punto interno de diagnóstico, no un conector de salida de línea de esta
tarjeta. No se debe llamar a ambos recorridos equivalentes sin especificar la
respuesta y la carga. La comprobación nueva verifica 14 grupos de pads y
17 componentes, además de las comprobaciones anteriores.

La [aproximación publicada por ST](https://www.st.com/resource/en/datasheet/tea2025.pdf)
permite caracterizar la realimentación y el acoplamiento de salida. Con los
270 Ω y 47 µF de esta placa resulta una ganancia aproximada de 31,25
(29,90 dB) y un polo de 10,58 Hz. Esa ganancia está por debajo de los 36 dB
recomendados por ST; no demuestra inestabilidad, pero impide dar la estabilidad
por validada con esta fórmula. Se omiten su término de ganancia unidad y las
dinámicas internas, por lo que sigue siendo una aproximación.

El cálculo independiente del acoplamiento de 470 µF da polos de 84,66 Hz para
una carga resistiva supuesta de 4 Ω, 42,33 Hz para 8 Ω y 0,0339 Hz para 10 kΩ.
Son escenarios, no mediciones ni modelos de altavoz. Muestran por qué quitar
toda la etapa puede cambiar los graves. No basta con aumentar el volumen.
Tampoco conviene multiplicar directamente el PCM por 31,25: hay que normalizar
la salida y conservar los niveles relativos y el margen antes del recorte.

La nueva herramienta `tools/characterize_power_stage.py` contrasta los cálculos
complejos con una formulación separada de polos y magnitudes. Rechaza tres
mutaciones aritméticas: omitir los 270 Ω, cambiar la capacidad de salida por
un factor diez y usar una carga de línea en lugar de la carga declarada.
No es una prueba RTL ni una validación de estabilidad, recorte, bootstrap,
ferritas o comportamiento de potencia. Fuentes y resultados tienen hashes en
`docs/power-stage-validation.json`. Los planos originales siguen intactos.

## Decisión para continuar

Actualización del 20 de octubre: la investigación de micrófono/AGC se conserva
como referencia y deja de ser un requisito previo para avanzar el periférico
de un PC FPGA. La fidelidad de protocolo y la fidelidad de una entrada
analógica original se validan por separado. Esto no declara terminada la
segunda ni elimina la función de grabación.

El camino digital ya dispone de `adc_sample` en `rtl/card/sb_card_mcu.sv`:
el MCU compara cada prueba de P1 con la muestra presente, según su firmware.
Un backend externo puede proporcionar esa entrada, con escala y sincronía
declaradas. No se retiene artificialmente una muestra durante toda la
conversión ni se sustituye la secuencia SAR por un byte leído a demanda.
La adaptación de un códec concreto y cualquier CDC quedan fuera del periférico.

| Alcance | Tratamiento al continuar |
|---|---|
| Funciones visibles por DOS | DSP, alternativas de firmware, bus, DMA, IRQ, síntesis, captura, gameport y MIDI según configuración; prioridad de implementación y pruebas. |
| Respuesta de audio relevante | Filtros equivalentes, mezcla, niveles, mute y remuestreo; conservar estados necesarios sin exigir un circuito por componente. |
| Captura digital | Utilizar la interfaz de muestras existente y probar sus comandos, tiempos y transporte. No requiere sintetizar el previo físico. |
| Entrada analógica original | Opción de fidelidad adicional, con previo/AGC equivalentes y límites declarados; sigue pendiente de contraste físico. |
| SPICE y modelos de fabricante | Herramientas de investigación fuera de síntesis y de entregas de firmware; no forman parte del core. |
| `sb_mic_linear` | Experimento RTL aislado con T2 abierto, sin integrar. Sus 932–936 ALM y 22 DSP estimados en Cyclone V no son un coste obligatorio del core. |

No hay que esperar a resolver el transistor del AGC o el macromodelo del
LM324 para cerrar bloques DMA máximos, MIDI, gameport o los contratos de
captura digital. La reproducción completa de la entrada analógica original
seguirá figurando como alcance adicional no validado hasta tener evidencia.
No se modifican aquí módulos, selección de firmware, menú ni integración.

1. Conservar las alternativas analógicas detalladas como referencia de cálculo.
2. Priorizar niveles y mezcla de las fuentes, filtros, mute y remuestreo para
   una salida digital portátil y eficiente.
3. Mantener la caracterización del amplificador separada. Su respuesta puede
   convertirse después en una opción equivalente de salida original, con
   carga y límites declarados, sin simular todos sus componentes.
4. Validar entrada analógica, controles y periféricos según las funciones
   habilitadas. El protocolo de la tarjeta no desaparece al omitir un conector.

`config/fidelity-scope.json` registra esta política. No implementa un menú,
reserva bits OSD ni cambia el selector de firmware. No se han añadido nuevos
costes de lógica, ni se han realizado fitting o pruebas de placa. Las cifras
de área anteriores siguen correspondiendo exclusivamente a sus bloques.

Reproducción local del cálculo, usando un directorio de salida nuevo:

```powershell
python -X utf8 tools/characterize_power_stage.py --output build/power-stage-recheck
```

La herramienta necesita la referencia local intacta y las dependencias numéricas
de las etapas anteriores. El paquete de esta evaluación contiene únicamente
documentación, herramientas propias y resultados; no es una entrega completa
del core ni incluye firmware, planos, PDF, ejecutables o fuentes externas.
