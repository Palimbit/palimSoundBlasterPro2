# Volumen cargado y acoplamiento a la entrada de potencia

19 de octubre de 2026. `rtl/analog/sb_dac_volume.sv` es una composición propia
MIT, opcional y aislada. Amplía las ecuaciones anteriores hasta la entrada del
TEA2025B. No está conectada a la tarjeta digital. Las composiciones y mediciones
anteriores se conservan; no se modifican fuentes de referencia ni de OlivettiPCS86.

## Evidencia y parámetros

En el [esquema, BOM y PCB fijados](https://github.com/schlae/snark-barker/tree/56ed836bd18a120ae084216a1a2f9f8f1fc77076)
S2 tiene referencia de compra `688-RK08H12100F3`. Se comprueban cinco grupos de
pads adicionales: cursor A–C1, C1–U4.10, cursor B–C14, C14–U4.7 y masa común.
Ambos condensadores son de 10 µF. La simulación sigue solamente la rama DSP
derecha; no constituye un modelo estéreo ni mezcla todavía FM, CMS o entradas.

El [catálogo de ALPS](https://docs.rs-online.com/35f5/A700000006802130.pdf),
pp. 373–376, sitúa la referencia en la familia de 10 kΩ con curva 15C.
Se adopta **10 kΩ como interpretación nominal de catálogo**, sin medición del
componente. La tabla consultada está extraída como texto; falta comprobar
visualmente su correspondencia y calibrar la ley del mando. No se ha inventado
una conversión de grados a atenuación. `volume_setting` selecciona la
fracción de resistencia inferior respecto al total: **0, 1/4, 1/2, 1**.
Estos valores no son porcentajes del recorrido angular ni niveles de dB.

La [ficha ST del TEA2025](https://www.st.com/resource/en/datasheet/tea2025.pdf),
tabla 4, indica 30 kΩ típicos de impedancia de entrada en estéreo a 9 V y 25 °C.
Se representan como carga incremental resistiva. Es una aproximación nominal,
sin límites garantizados de variación, polarización ni comportamiento de gran
señal. La misma cifra se comprobó visualmente en la página 3 de la
[edición ST de junio de 1994](https://www.rcscomponents.kiev.ua/datasheets/1523sf.pdf).
El PDF queda sólo en `work/`; su SHA-256 y consulta están registrados en
`dac-volume-sources.json`. No se redistribuyen documentos externos.

## Seis estados y carga del cursor

Se conservan `z`, `y`, `m`, `c` y `t` de `dac-switched.md`, y se añade
`w = V(cursor) − V(entrada)` de C1. Las tensiones son incrementales respecto
al reposo; no representan la polarización DC ni la secuencia de alimentación.
La salida `input_volts` es la entrada incremental de U4.10, antes de amplificar.

Para `0 < α < 1`, con `Rp=10k`, `Ri=30k`, `Ru=(1−α)Rp`, `Rd=αRp`:

```text
G = 1/Ru + 1/Rd + 1/Ri
kT = (1/Ru)/G; kC = (1/Ri)/G
cursor = kT·t + kC·w
entrada = cursor − w
t' = [(m−c−t)/R4 − (t−cursor)/Ru] / C36
w' = entrada / (Ri·C1)
```

Aquí la prima denota derivada temporal. Las otras ecuaciones
mantienen la formulación anterior; `dc/dt=(m−c−t)/(R4·C42)`.
En el extremo inferior el cursor está a masa: el filtro ve Rp y la entrada
es `−w`; C1 se descarga con constante nominal Ri·C1=0,3 s.
En el extremo superior el cursor coincide con `t`: la carga adicional es
`(t−w)/Ri` y C1 sigue `dw/dt=(t−w)/(Ri·C1)`.

Cambiar volumen conserva los seis estados en el instante de cambio. No se
limita a multiplicar el PCM ni borra C1. Una conmutación resistiva ideal al
mínimo puede dejar un transitorio de descarga en la entrada; no es una
predicción medida del ruido de contacto. El mute sigue siendo el clamp ideal
anterior: proyecta `z=−y`; las demás cargas se conservan. Queda pendiente
la base R27/C52 y el comportamiento real de T1 y los amplificadores.

## Implementación y pruebas

Se usa exponencial de matriz con entrada retenida (ZOH) a 192/384 kHz, estados
Q28 y coeficientes Q30. Hay siete filas de siete productos: seis estados más
la salida incremental calculada desde los estados nuevos sin redondear.
Se redondea una vez por fila, al más cercano con empates alejados de cero,
y se detecta saturación al rango de −8 a casi +8 V.

La captura exige `ready`. Código DAC, mute y volumen quedan registrados.
Hay 49 ciclos de productos y confirmación en el ciclo 50 tras capturar;
separación mínima entre capturas: 51 ciclos. El caso probado más exigente
dispone de 73 ciclos. El multiplicador 32×32 se comparte. Una petición
ocupada activa `overrun`; reset y deshabilitación cancelan y borran estados.
Todo el bloque usa un solo reloj. No tiene CDC ni menú de máquina.

`volume_reference.py` contrasta la exponencial con un cálculo independiente
por autovalores y la respuesta con divisores de impedancias complejas separados,
incluidos ambos extremos. Comprueba estabilidad de todos los polos. La batería
registra en el campo `poles` sólo sus partes reales, usadas para comprobar
estabilidad; ese campo no enumera las partes imaginarias. La prueba
RTL compara cada estado con un modelo entero exacto y con el modelo en voltios;
incluye tonos, DAC aleatorio, cambios de los cuatro ajustes, memoria de C1,
mute/desmute, reset, deshabilitación, overrun y entradas cambiantes durante MAC.
Los negativos introducen volumen vivo, borrado de C1 e ignorar el ajuste.

```powershell
python -X utf8 tools/dac_volume_model.py
python -X utf8 tools/volume_reference.py
python -X utf8 tools/qualify_dac_volume.py --output build/dac-volume-recheck --negative-controls
python -X utf8 tools/simulate.py --output build/hdl-volume-recheck --negative-controls
python -X utf8 tools/synthesize_dac_volume.py --output build/dac-volume-area-recheck
```

Los nombres de salida deben ser nuevos. Verilator, Quartus y dependencias
numéricas siguen la configuración local de las etapas anteriores. La evidencia
definitiva está en `dac-volume-validation.json`, identificada por hashes de
fuentes, trazas y registros. Una primera corrida `dac-volume-qualified` fue
reemplazada por `dac-volume-final`: se corrigió el tipo de excepción que recoge
un fallo numérico deliberado y se repitió toda la batería con fuentes fijadas.
No hubo cambio en RTL ni en coeficientes por ese ajuste del comprobador.

## Límites que quedan

No hay modelo de ganancia, recorte, potencia, bootstrap ni carga de altavoz del
TEA2025B. Su ganancia tampoco se deduce sólo de la cifra típica de catálogo:
la red externa de realimentación de esta tarjeta debe incorporarse primero.
También faltan tolerancias, ley angular de S2, otros recorridos de audio,
transitorios físicos, antialias y remuestreo antes de conectar esta alternativa
a la tarjeta. La síntesis mide sólo área del bloque: no es fitting, cierre de
temporización ni prueba de placa. No hay datos de firmware en las fuentes.
