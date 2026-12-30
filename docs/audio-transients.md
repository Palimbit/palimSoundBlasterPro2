# Transitorios y márgenes de la cadena compuesta

20 de octubre de 2026. Ampliación de `audio-response.md`. Se conserva el RTL
y su estimación de área; se añaden estímulos eléctricos sintéticos, una
referencia continua estéreo y comprobaciones de rangos finitos.

## Estímulos y controles

Se usan las cuatro configuraciones de respuesta global: 50 MHz/384→48 kHz,
28,125 MHz/192→48 kHz, 50 MHz/192→96 kHz y 28,125 MHz/384→96 kHz.
Cada una ejecuta dos escenarios desde un reset de toda la cadena:

1. **Pasos y controles, 42,667 ms.** Silencio, códigos DAC 255→0→255,
   mute DSP, cambio de código 64→192 durante mute, desmute, activación OPL
   a +1 V y CMS a −2/−1 V, volumen 1→½→¼→0→1 y retirada de todas las
   fuentes. Se conservan 65.536 extremos finos, incluidas todas las muestras
   de arranque; no se descartan los transitorios.
2. **Sobrecarga artificial, 10,667 ms.** OPL +7→−7→0 V, DAC 255→0 y
   CMS 0→−2→0 V en ambos canales, con volumen 1. Son tensiones de estrés,
   fuera de la escala de ensayo nominal OPL, sin atribución a un chip real.
   Se conservan 16.384 extremos finos. La mezcla sigue dentro del rango Q28.

El segundo caso exporta por la cadena habitual de ±4 V y, en paralelo en el
banco, por otro normalizador de ±1 V alimentado por el mismo FIR. Se exigen
saturación positiva y negativa en esa salida estrecha y sus indicadores
correctos; las últimas 64 muestras deben volver al rango. La cadena habitual
no debe saturar, ni declarar desbordamientos o clipping intermedio.

Los cuatro cambios de volumen se fuerzan **durante un cálculo activo** de la
red común. La selección anterior debe mantenerse durante ese trabajo; la
siguiente selección se comprueba contra el control externo observado en su
ciclo de captura. No se infiere el resultado esperado del ajuste ya retenido
por el DUT. No se cambia la política de perfil MCU ni el reset DSP.

## Referencia y significado del tiempo

`audio_transients_model.py` compone 17 estados: tres DSP, dos OPL, tres por
canal CMS y tres por canal de salida común. Sigue cada transición de fuente
observada a resolución del reloj. El mute es un clamp ideal: impone z=−y,
conserva y y la salida de mezcla, y no borra los condensadores comunes.

Las matrices se contrastan con las impedancias independientes de las tres
ramas y con otra exponencial por Taylor de listas escalares. Se comprueba
estabilidad de cada topología; la coordenada redundante del clamp puede tener
un polo cero, restringido por z=−y. No es un modelo del transistor físico.

El contrato actual captura el volumen al aceptar el trabajo de un extremo
fino. Ese ajuste gobierna el **intervalo representado completo** anterior a
ese extremo; las coordenadas de los condensadores se conservan. La referencia
continua aplica exactamente ese contrato, sin pretender que sea un mando
asíncrono físico de resolución infinita. El instante de captura está 28 ciclos
después del extremo lógico. No se utiliza el instante de publicación PCM como
instante de la señal.

Tras la referencia continua se muestrea en los extremos reales de la rejilla
de 192/384 kHz y se aplica el mismo FIR cuantizado. La comparación es anterior
a PCM16 y conserva sus 24 muestras de retardo. Las curvas incluyen el arranque,
pasos, cambios de volumen y colas; no sólo las partes estacionarias.

En paralelo se reconstruyen las contribuciones enteras DSP/OPL/CMS, la suma,
los seis estados Q36 de salida, cada resultado FIR y cada palabra PCM.
Todas las contribuciones finas y estados comunes registrados deben coincidir
exactamente. El error numérico de la red común se mide además frente a su
interpolación flotante usando las mismas entradas de mezcla.

## Límite observado con el salto artificial

El primer sondeo aplicó 100 µV a ambos escenarios. Pasó el caso de controles,
pero el salto OPL de 14 V dio unos 364 µV de diferencia en 50 MHz/384→48 kHz.
La composición entera seguía coincidiendo exactamente. Ese diagnóstico se
conserva: el umbral fallido no se presenta como un resultado aprobado.

Los criterios finales se separan explícitamente: 100 µV para el escenario de
controles y 1 mV para la sobrecarga artificial. Estos son límites numéricos
de ensayo, no tolerancias deducidas de una placa ni una nueva afirmación de
fidelidad física. Se conservan el máximo y RMS reales para cada configuración.

Para comprobar la causa se repite la sobrecarga con **modelos flotantes** a
1,536, 3,072 y 6,144 MHz, manteniendo los mismos eventos de reloj, rejilla de
salida y FIR. Se exige que cada refinamiento reduzca el máximo a menos de la
mitad del anterior. Esto separa la aproximación temporal del redondeo entero.
Las dos tasas superiores son experimentos numéricos: no se implementan en RTL
ni tienen estimación de recursos, capacidad de servicio o temporización.

## Qué márgenes se informan

- Máximos observados de estados de fuente, mezcla, estados y salida común y FIR.
  Los picos de estados de fuente proceden del modelo entero cuyas contribuciones
  se verifican en cada extremo; los seis estados comunes sí se cotejan directamente.
- Distancia del pico FIR al rango PCM habitual de ±4 V, en voltios y dB.
- Máximos de los totales MAC efectivos del propio RTL: fuentes de 68 bits,
  salida común de 84 y FIR de 72. Los bits de margen son la distancia logarítmica
  al límite con signo, no una demostración formal para todas las entradas.
- Clipping correcto de la salida de ±1 V y vuelta al rango sin reiniciar.
- Cola no nula con volumen cero: C1 conserva carga. Los 42,667 ms del ensayo
  no alcanzan el asentamiento completo de las constantes de tiempo más lentas.

Se rechazan tres errores deliberados del análisis: borrar C1 al poner volumen
cero, borrar todos los estados DSP al activar mute y usar la escala PCM de
±1 V como referencia para la salida de ±4 V. La regresión original se ejecuta
con sus dos mutantes RTL. No son tres modificaciones de la implementación.

## Reproducción y alcance

```powershell
python -X utf8 tools/qualify_audio_transients.py --output build/mi-transitorio
python -X utf8 tools/simulate.py --output build/mi-regresion --negative-controls
python -X utf8 tools/package_audio_transients.py
```

Las salidas deben ser nuevas. El empaquetador usa los directorios finales
identificados de esta sesión y verifica fuentes, herramientas, mapas de área
reutilizados, referencia inalterada y cada traza. El banco y los modelos son
MIT. No necesita firmware, motores nativos ni material externo nuevo.

Dos intentos de regresión se interrumpieron al llenar el disco con cabeceras
precompiladas del compilador C++. La ejecución entregada usa una regla local
sin esa caché, sin cambiar fuentes Verilator ni C++ generado:

```powershell
$env:MAKEFILES=(Resolve-Path tools/low_disk_make.mk).Path.Replace('\','/')
python -X utf8 tools/simulate.py --output build/mi-regresion-sin-pch --negative-controls
Remove-Item Env:MAKEFILES
```

La configuración, su hash y los registros de compilación se conservan con
la regresión. Las trazas históricas voluminosas se comprimieron con NTFS;
su contenido y rutas se mantienen y se verifican por hash.

`audio-transients-validation.json` y `audio-transients-evidence/` contienen
resultados, hashes y curvas. El paquete incluye código/documentación y esta
evidencia; no duplica las carpetas históricas de trazas. Excluye firmware,
referencias, herramientas, productos de compilación y ficheros de programación.

No cambian la escala física OPL/CMS, el modelo ideal de mute o la interpretación
resistiva del volumen. Quedan calibración, más señales nativas y combinaciones
de peor caso, asentamiento prolongado y casos de periféricos. No hay integración
de máquina, fitting, cierre temporal, bitstream ni prueba de placa.
