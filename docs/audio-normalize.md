# Unidades de salida y revisión de escalas

19 de octubre de 2026. Se añade `rtl/analog/sb_audio_normalize.sv`, propio MIT,
opcional y aislado. Convierte tensiones incrementales Q28 a PCM firmado de
16 bits con referencia explícita, redondeo y saturación. No filtra ni elimina
continua, no remuestrea y no añade una etapa de potencia. Las fuentes y
mediciones anteriores permanecen intactas.

## Qué se ha establecido sobre las fuentes

El [documento Yamaha YM3014B](https://www.bitsavers.org/components/yamaha/YM3014B_199403.pdf),
pp. 2–3, describe un DAC con mantisa de diez bits y exponente de tres, con
salida centrada en una referencia interna. Su texto da una amplitud máxima
de un cuarto de VDD. La placa usa los dos seguidores previstos por el DAC.
Una salida PCM lineal de 16 bits no identifica por sí sola esos códigos serie.
La relación exacta entre ambos recorridos sigue pendiente de contraste.

La inspección de las fuentes OPL ya existentes, identificadas por los hashes
de `opl_context.py`, confirma operadores de 13 bits, suma de canales con factor
dos, salida limitada a 16 bits y desplazamiento final cero. El control externo
`opl_volume` debe estar a cero para comparar la escala sin atenuación añadida.
No se ha copiado, cambiado ni compilado OPL2 en esta revisión. Igualar su PCM
extremo al máximo analógico de catálogo sería una hipótesis, no una calibración.

La [ficha Philips/Mullard SAA1099](https://sam.speccy.cz/systech/saa-1099_data_sheet.pdf),
pp. 3 y 7–8, identifica salidas que extraen corriente. Con resistencia de
referencia de 10 kΩ y carga de ensayo de 820 Ω declara 155–270 µA por voz.
La placa tiene referencias de 10 kΩ, cargas de 1,5 kΩ y dos chips compartiendo
cada carga. El rango de ensayo no puede trasladarse como calibración garantizada
a esa topología. Hace falta caracterizar el comportamiento en esas condiciones.

El núcleo CMS fijado usa una salida nativa positiva de ocho bits. La aritmética
observada da pico de 42 unidades para una voz a máximo y 255 para seis voces;
el wrapper existente lo desplaza seis bits, hasta 16.320. Esto fija las unidades
del modelo, no amperios por unidad. No debe restarse un punto medio fijo a una
salida CMS silenciosa: su corriente y la evolución de los acoplamientos se tratan
en los bloques correspondientes.

`tools/audit_source_levels.py` comprueba estos hechos sin modificar referencias,
verifica seis grupos de pads y los componentes implicados, y registra hashes
de los PDF consultados, del CMS fijado y de las 23 fuentes OPL usadas sólo como
contexto de lectura. Los PDF se conservan únicamente en `work/` y no se incluyen
en la entrega. La revisión no afirma una calibración absoluta terminada.

## Contrato del normalizador

Las entradas son dos tensiones incrementales Q28, con rango de −8 a casi +8 V,
ya tratadas por la cadena de audio elegida. Si se parte del mezclador previo
a C42/C43, todavía hay que resolver el acoplamiento correspondiente; este bloque
no autoriza a omitirlo ni a duplicarlo. Tampoco acepta directamente PCM bruto de
OPL2 o CMS como si fueran tensiones.

El parámetro `FS_POW` permite referencias de **1, 2, 4 u 8 V**, mediante
`FS=2**FS_POW`. Su valor por defecto, 4 V, es una elección de escala para la
salida digital, no una tensión medida, una ganancia del amplificador o una
garantía de que cualquier mezcla quede dentro del margen.

```text
PCM ideal = tensión_en_voltios · 32768 / FS
```

Se redondea al entero más cercano, con empates alejados de cero, y se limita
al rango −32768…32767. El cálculo amplía el signo antes de formar el módulo
para admitir correctamente la entrada Q28 mínima. No hay multiplicadores:
la conversión usa desplazamiento constante, suma, comparación y selección.

Con la referencia de 4 V:

| Entrada incremental | PCM | Saturación numérica |
|---|---:|---|
| −4 V | −32768 | No |
| −1 V | −8192 | No |
| 0 V | 0 | No |
| +1 V | 8192 | No |
| +2 V | 16384 | No |
| +4 V | 32767 | Sí |

Los indicadores de cada canal se calculan después del redondeo. Por la asimetría
del PCM firmado, el extremo positivo y algunos valores inmediatamente inferiores
al límite producen saturación del código. Esto no identifica recorte analógico.
Para muestras sin saturación, el error máximo es medio LSB de salida: con 4 V,
61,035 µV. La precisión anterior de los modelos internos no equivale a la
resolución del PCM exportado.

`ready=reset_n && enabled`. Cada flanco con `sample_enable` registra la salida
y activa `valid`; admite entradas consecutivas en cada ciclo. Si no hay muestra,
conserva datos e indicadores y baja `valid`. Los indicadores no son acumulativos.
Reset o deshabilitación borran salidas, indicadores y `valid`. Un solo reloj;
el cruce de dominios y la frecuencia efectiva de exportación quedan fuera.

## Validación

La batería recorre los 65.536 códigos PCM en el centro de cada código para las
cuatro referencias, sondea las transiciones de medio LSB cerca de cero y los
extremos y en posiciones interiores, añade entradas aleatorias de 32 bits y
comprueba streaming, pausas, reset y deshabilitación. Se repite con 50 y 28,125 MHz.
El oráculo usa cociente y resto enteros, separado de la implementación por
desplazamientos. Compara ambos canales y sus indicadores por cada muestra.

Dos negativos introducen truncamiento hacia cero y desbordamiento en el extremo
positivo. Deben fallar en la comparación numérica. Se repite además la regresión
original con sus controles negativos. La síntesis mide el bloque aislado con
la referencia por defecto de 4 V en Cyclone IV y V; no atribuye cifras de área
a las otras elaboraciones ni a una tarjeta integrada.

```powershell
python -X utf8 tools/audit_source_levels.py --output build/source-levels-recheck
python -X utf8 tools/qualify_audio_normalize.py --output build/normalize-recheck --negative-controls
python -X utf8 tools/simulate.py --output build/hdl-normalize-recheck --negative-controls
python -X utf8 tools/synthesize_audio_normalize.py --output build/normalize-area-recheck
```

Los directorios deben ser nuevos. La revisión requiere los PDF locales con los
hashes registrados y las referencias de las etapas anteriores, además del
contexto OPL existente en modo de lectura. Los resultados están en
`audio-normalize-validation.json` y `audio-normalize-evidence/`.

## Siguiente trabajo

Fijar la escala física de OPL2 y CMS con estímulos de registros conocidos,
captura del formato serie y niveles analógicos bajo alimentación y carga
declaradas. Para CMS hay que comparar cada chip solo y ambos juntos.
Después se podrá cerrar la conversión a unidades del mezclador y el margen
de salida. El remuestreo y antialias siguen pendientes y pueden desarrollarse
por separado con entradas de prueba definidas. No hay integración de máquina,
fitting, cierre de temporización ni prueba de placa en esta etapa.
