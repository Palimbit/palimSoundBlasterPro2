# OPL2 filtrado y suma por índice de muestra

20 de octubre de 2026. Alternativa local de audio: `sb_opl_prefilter` procesa
el nivel retenido del OPL2 y `sb_audio_frame_sum` reúne contribuciones ya
filtradas de OPL2, CMS y DSP. El ensayo utiliza OPL2/CMS reales de los núcleos
fijados y **un término DSP sintético**. Todavía no conecta el DAC DSP real,
volumen, FIR y PCM en una cadena completa ni modifica la tarjeta digital anterior.

## Rama equivalente OPL2

La entrada es tensión equivalente con signo Q28. Se extraen los estados OPL
de `mixer_model.py`: nodo compartido C57 de 4,7 nF, R35 de 2,2 kΩ, dos ramas
de 15 kΩ y el polo de mezcla de 10 kΩ / 1 nF por canal. La contribución OPL
es idéntica en ambos canales; su ganancia continua es −10000/(15000+4400),
aproximadamente −0,515464. La doble carga ya está incluida: no se duplica
la contribución ni se vuelve a pasar por la entrada OPL del mezclador completo.

Se promedia cada intervalo de reloj a 1,536 MHz, se actualizan dos estados
con un MAC y se publica cada cuatro u ocho intervalos a 384/192 kHz.
Los coeficientes Q30 se derivan de la exponencial exacta para cada duración:
32/33 ciclos a 50 MHz, 18/19 a 28,125 MHz. Los estados se conservan en Q28;
se redondea simétricamente y se satura, registrando el recorte. La media de
entrada a esa tasa rápida sigue siendo una aproximación a las transiciones
del nivel nativo, y se compara por separado con la red continua que las sigue.

El estado queda calculado 20 ciclos después del cierre del intervalo. Un
retardo de publicación de cinco ciclos iguala la rama CMS existente:
ambas salidas aparecen en **cierre +25 ciclos** y representan el mismo
cierre de rejilla, no el instante de publicación. La fase se inicia con
la habilitación común. Reset/deshabilitación cancela el trabajo y borra
estados; el mute de fuente cambia el nivel a cero sin borrar la cola RC.

## Contrato de la suma

`sb_audio_frame_sum` recibe tres contribuciones estéreo **ya filtradas y en
las mismas unidades Q28**, con índice de muestra. Para OPL se envía el mismo
valor a izquierda y derecha. Tiene un registro por fuente y sólo suma cuando
los tres índices coinciden con el siguiente esperado. Tolera diferencias
de latencia, con admisión y reposición simultánea al emitir una muestra.
La suma interna tiene 34 bits y satura a 32, con indicador de recorte.

Las entradas `*_valid` son pulsos de petición de un ciclo; el productor debe
comprobar `*_ready` antes de enviarlos. Mantener una petición cuando no hay
capacidad provoca error, no es un protocolo que conserve valid hasta ready.
Un índice adelantado, repetido o discordante, o una petición sin espacio,
activa `protocol_error` hasta reset/deshabilitación y bloquea admisiones.
No hay timeout: si falta una fuente espera, por lo que el consumidor debe
vigilar la cadencia. Una fuente silenciada o ausente debe aportar ceros
con el índice correspondiente. Los tags de 32 bits se envuelven naturalmente;
la prueba aislada fuerza envolvimiento con cuatro bits.

El reset define una época de audio y debe ser coherente entre productores.
**No debe conectarse al reset de puerto DSP**, que no reinicia OPL/CMS ni
el perfil MCU. Se mantiene un único reloj síncrono; no se implementa CDC.
La integración deberá respetar el caudal del consumidor: la salida no tiene
backpressure y la reducción FIR debe aceptar cada muestra publicada.

## Pruebas identificadas

`build/opl-alignment-qualified/result.json` registra fuentes antes de compilar,
verifica al finalizar sus hashes y los de las 23 dependencias OPL externas,
y ejecuta 50/28,125 MHz × 192/384 kHz. Son **65.536 salidas** y **393.218
ventanas rápidas** comprobadas, incluidos hasta tres trabajos finales mientras
se drena la suma. Se comparan exactamente medias, dos estados OPL, muestras
CMS con su modelo independiente y la suma etiquetada completa.

Se programan FM, cambio de frecuencia, volumen externo 1/2, mute/reanudación
y key off/on; CMS sigue con ambos canales y añade ruido. Se verifica la
cadencia nativa racional de 3579545/72 muestras por segundo. El máximo error
entero frente al modelo flotante con las mismas medias es 40,98 nV equivalentes.
Frente a la misma red continua siguiendo cada transición, el máximo observado
es 54,09 µV y el mayor RMS es 0,9671 µV. Son resultados de estos estímulos y
escalas, no cotas generales de alias, ruido, distorsión o fidelidad física.
La matriz se contrasta además con una solución modal y la impedancia cargada;
el máximo desacuerdo de matriz es 2,23e−16.

La escala OPL de ensayo es `PCM16 × 8192` en Q28: escala completa ≈1 V
equivalente. CMS usa el máximo público de un chip, 16320, como −1 V; dos
chips pueden sumar −2 V. **No es calibración física ni relativa YM3014B/SAA1099.**
No se reconstruye aquí el formato serie ni la conversión interna del YM3014B.
El término DSP es una secuencia de prueba ya filtrada, demorada entre 42 y
54 ciclos tras el cierre. La suma aparece entre +43 y +55, siempre del índice
correcto, mientras OPL/CMS publican a +25. El reset global del MCU y su
firmware no participan en este banco.

Se rechazan tres errores deliberados: índice DSP incorrecto, publicación OPL
un ciclo antes y coeficientes que ignoran la duración larga del intervalo.
Una segunda batería en Icarus de cuatro estados comprueba **4.353 sumas**,
4.096 con extremos aleatorios y llegadas desiguales, 256 consecutivas a una
por ciclo, wrap de tags, saturación y cuatro fallos de protocolo. Detecta
también las variantes que envuelven la suma en vez de saturarla o ignoran tags.
Pasa de nuevo `tools/simulate.py --negative-controls` con sus seis casos.

## Recursos aislados

Quartus 21.1, Analysis & Synthesis, sin fitting, Fmax, cierre temporal ni placa:

| Bloque | Cyclone V | Cyclone IV E | Registros | RAM |
|---|---:|---:|---:|---:|
| Rama OPL, ambos relojes/tasas | 499–503 ALM, 3 DSP | 1.470–1.489 LE, 8 multiplicadores de 9 bits | 506–509 | 0 |
| Suma por tags de 32 bits | 241 ALM, 0 DSP | 644 LE, 0 multiplicadores | 422 | 0 |

No incluyen los generadores OPL/CMS ni la cadena DSP/exportación. No se suman
estos números al total histórico de la tarjeta: el conjunto debe sintetizarse
cuando exista la composición. Las diez síntesis no presentan aviso 276027.

## Reproducción, procedencia y siguiente paso

```powershell
python -X utf8 tools/qualify_opl_alignment.py --output build/opl-alignment-repeat --negative-controls
python -X utf8 tools/qualify_audio_frame_sum.py --output build/frame-sum-repeat
python -X utf8 tools/synthesize_audio_alignment.py --output build/audio-alignment-area-repeat
python -X utf8 tools/simulate.py --output build/hdl-alignment-repeat --negative-controls
python -X utf8 tools/package_opl_alignment.py
```

Cada runner necesita una carpeta nueva. El empaquetador entrega la ejecución
identificada, no selecciona automáticamente los directorios de repetición.
`docs/opl-alignment-validation.json` y `opl-alignment-evidence/` conservan
trazas, rechazos, informes y hashes. No se incluyen binarios de simulador.

Los dos bloques nuevos, coeficientes, modelos y prueba aislada de suma son MIT.
El banco que compone OPL y CMS es GPL-3.0-or-later. Se consume el OPL existente
en sólo lectura a través de `opl_context.py`, con la procedencia y licencias
de `opl.md`; no se copia su HDL. CMS sigue fijado y sin modificar. La referencia
Snark Barker y sus 53 archivos permanecen intactos; no se usa ni se distribuye
firmware en esta batería.

Queda conectar el DAC DSP real a esta referencia temporal, aplicar su parte
de mezcla **una sola vez** y componer volumen/acoplamiento, FIR y PCM.
Después habrá que medir área del conjunto y ampliar cobertura de reset,
caudal, recorte y transitorios. La calibración física, los casos pendientes
de periféricos y las fases de integración/fitting siguen en `project-status.md`.
