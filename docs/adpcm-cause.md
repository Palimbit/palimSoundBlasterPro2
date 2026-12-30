# Causa de las diferencias ADPCM

Investigación del 18 de octubre de 2026. Las diferencias de `streams.md` se
reproducen con un segundo modelo 8051 independiente y se ha aislado la causa
de la divergencia Creative/Anchor mediante una intervención de un solo byte
en copias privadas de laboratorio. No se ha cambiado JT8051 ni el RTL propio.

## Contraste independiente

Se usa el [núcleo emu8051 de Jari Komppa](https://github.com/jarikomppa/emu8051/tree/5dc681275151c4a5d7b85ec9ff4ceb1b25abd5a8),
commit `5dc681275151c4a5d7b85ec9ff4ceb1b25abd5a8`. Su intérprete de instrucciones
y sus timers están escritos en C, con callbacks para puertos y MOVX. Se han
verificado las declaraciones MIT de core.c, opcodes.c, disasm.c y emu8051.h;
ninguno se ha modificado. Sólo se compilan esos componentes con GCC y el
anfitrión original `tests/sb_independent.c`; no se ejecuta su interfaz gráfica.
El propio proyecto excluye de su objetivo la precisión por ciclo de los pines.

El anfitrión C representa buzones, DAV, DRQ e IRQ por callbacks, sin utilizar
los módulos HDL. Comparte la interpretación funcional de los latches de la
tarjeta; no proporciona una segunda validación eléctrica del esquema. El
decodificador de instrucciones, registros, aritmética y timers son los del
emulador independiente. Las entradas son las mismas ROM privadas y los
mismos 18 bytes DMA de la etapa anterior.

Resultado: 12 casos por ROM, 24 ejecuciones originales. Cada secuencia se
compara con las dos trazas RTL de 50 y 28,125 MHz: **48 comparaciones exactas
de todas las muestras**, incluidas las repetidas. Se comprueba además que
no hay lectura de buzón vacío, sobreescritura, desbordamiento de pila ni
instrucción ilegal. Los avisos de conservación PSW/ACC al retornar de ISR
se registran como política del depurador, no como excepciones del procesador:
el 8051 no obliga a una ISR a conservar esos registros. No se usan las
marcas de tiempo de emu8051 para validar los tiempos de JT8051 o del chip.

## Localización en el contador del firmware

R3 cuenta las muestras pendientes del byte comprimido. Al arrancar un bloque
separado de 4 bits sin referencia, la ROM Creative carga 4 y la ROM Anchor
carga 2. La siguiente ISR decrementa ese contador antes de descodificar.
Por tanto, del primer byte de la continuación salen tres muestras en
Creative y una en Anchor, aunque un byte de ese formato representa dos.
El resto del bloque conserva las mismas reglas y el mismo estado acumulado.

En el estímulo concreto, el primer bloque da 17 muestras en ambos. El segundo
da 19 en Creative y 17 en Anchor: totales 36 y 34. La reproducción continua
produce 35. Las trazas del segundo modelo contienen PC, cambios de R3 y cada
escritura DAC, de modo que puede verificarse la secuencia sin publicar código
o bytes de las ROM.

En los recorridos encolados/auto-init y en continuaciones de 2,6 y 2 bits,
la traza sitúa la muestra de menos en el primer byte comprimido del nuevo
bloque: se precarga, se establece el contador y el siguiente paso decrementa
antes del primer descodificado. Ambos modelos coinciden también en esos
recorridos. La intervención causal siguiente se limita a la divergencia de
la continuación separada de 4 bits; no se han parcheado todos esos caminos.

## Intervención causal y controles

Se localiza el inmediato del contador a partir de la traza, y se cambia sólo
ese byte en una copia canónica de 4 KiB situada en build. Los originales
permanecen intactos. Las tres intervenciones ejecutan los doce casos cada una:

| Copia experimental | Resultado de la continuación de 4 bits |
|---|---|
| Creative: contador 4 a 2 | 34 muestras, idénticas a Anchor original |
| Creative: contador 4 a 3 | 35 muestras, idénticas a su bloque continuo original |
| Anchor: contador 2 a 3 | 35 muestras, idénticas a su bloque continuo original |

En cada intervención los otros once casos mantienen exactamente sus muestras.
El comparador rechaza la variante al contrastarla con su perfil original:
son controles positivos de causalidad y negativos frente a una igualdad
falsa. Se conservan hashes y trazas, pero no ROM, fragmentos de código ROM,
archivos de parche ni variantes nuevas en el menú. No se modifica el firmware
utilizado por los perfiles normales.

## Consecuencia para la fidelidad

La evidencia sitúa la divergencia Creative/Anchor en la inicialización del
contador de esas ROM, y no en una discrepancia del intérprete JT8051 frente
al modelo independiente. Forzar desde el puente un número ideal de muestras
alteraría el comportamiento de los perfiles originales en estos casos.
Se conserva la reproducción actual y se documenta esta peculiaridad.

Esto cierra la sospecha concreta sobre esa divergencia en las condiciones
ensayadas. No certifica todos los comandos, pines o tiempos del 8051, ni
sustituye una medición de hardware. La prueba física posterior puede centrarse
en este caso mínimo y en los tiempos de DAC/DRQ/IRQ; no es necesario cambiar
de núcleo para resolver la diferencia observada aquí.

## Reproducción

Preparar emu8051 como dependencia externa, manteniendo el commit indicado:

```powershell
git clone https://github.com/jarikomppa/emu8051.git reference/emu8051
git -C reference/emu8051 checkout 5dc681275151c4a5d7b85ec9ff4ceb1b25abd5a8
python tools/investigate_adpcm.py --output build/contraste-nuevo --creative RUTA/sbv202.hex
python tools/package_investigation.py --results build/contraste-nuevo
```

El runner verifica commit, fuentes por archivo, licencias y hashes de las
trazas RTL previas. La dependencia, los binarios de herramientas y las ROM
quedan fuera del paquete. `independent-dependency.json` registra procedencia;
`independent-validation.json` y `independent-evidence/` conservan resultados.
El RTL medido por las síntesis anteriores sigue teniendo los mismos hashes;
no se repiten síntesis ni baterías de RTL ajenas a esta investigación.
