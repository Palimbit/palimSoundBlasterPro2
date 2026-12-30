# Selector de DSP preparado para menú

La misma interfaz puede ejecutar dos implementaciones: la MCU JT8051 con
firmware, o el prototipo HDL por comandos. La MCU admite dos perfiles de ROM.
Esto permite comparar las opciones sin modificar el núcleo ni duplicar OPL2.

## Opción de menú

| Valor | Etiqueta propuesta | Implementación | ROM externa |
|---|---|---|---|
| 0 — predeterminado | Creative 2.02 | JT8051 | Banco 0 |
| 1 | Anchor 2.01 | JT8051 | Banco 1 |
| 2 | HDL experimental | Comandos HDL propios | Ninguna |
| 3 | Desactivado | Ninguna activa | Ninguna |

La definición legible por herramientas está en `config/dsp-menu.json`. Se ha
implementado el selector RTL y su contrato, **no el menú OSD de OlivettiPCS86**.
No se ha modificado su repositorio ni se han asignado bits de configuración
que pudieran interferir con otros trabajos en curso. La integración futura
debe reservar dos bits libres, crear la opción y conectarlos a requested_profile.

Creative y Anchor son perfiles de firmware distintos sobre la misma MCU; HDL
experimental es otra implementación con un subconjunto de comandos. La selección
no implica compatibilidad idéntica. Las ROM mantienen su procedencia documentada
y quedan fuera del paquete. El menú final debe ofrecer sólo perfiles cuyo banco
de ROM haya sido cargado y verificado por el sistema.

## Aplicación al reiniciar el sistema

`rtl/sb_profiles.sv` recibe `requested_profile[1:0]`, conserva
`active_profile[1:0]` y expone `profile_pending`. Sólo captura la solicitud
durante `reset_n==0`, muestreada con clk. Fuera de ese reset mantiene tanto la
implementación como el banco de ROM. El mensaje de menú es «Se aplicará al
reiniciar el sistema». Restablecer el valor solicitado al activo cancela la
solicitud pendiente sin interrumpir el periférico.

El reset DSP por puerto base+06 **no aplica cambios de perfil**. El chip sigue
siendo el mismo, conserva su RAM de trabajo y devuelve la versión del perfil
activo. Este comportamiento evita cambiar de firmware al ejecutar un driver
que simplemente reinicializa la tarjeta.

El reset de máquina enmascara inmediatamente PCM, pcm_valid, IRQ y DMA. Los
núcleos inactivos permanecen en reset y no reciben bytes DMA. Un byte con ack
coincidente con ese reset no se acepta. La tarjeta desactivada devuelve FF en
sus puertos, sin IRQ/DMA ni actividad ROM; el puerto MIDI de salida queda alto.

Esto **no sustituye el arbitraje del sistema**: antes de liberar el nuevo perfil,
el padre debe cancelar o drenar las transacciones pendientes del backend CPU/DMA,
reiniciar su 8237/PIC según su contrato y estabilizar la configuración y las ROM.
Un reset limitado al periférico no puede descartar por sí solo una respuesta
de memoria antigua que llegue más tarde. El banco prueba el reset compartido
con un proveedor DMA sintético, no el backend real de OlivettiPCS86.

Las solicitudes de menú, enabled e io_base deben estar sincronizadas y estables
en el dominio de clk. El selector no genera reset de máquina ni implementa
persistencia del menú: ambas funciones corresponden al sistema anfitrión.

## Interfaz y memoria

Se conservan los puertos directos de bytes, base configurable, DMA de reproducción
de 8 bits, IRQ y PCM firmado. Cada strobe es una transacción de un ciclo; el padre
debe filtrar E/S frente a memoria/INTA y adaptar su propio protocolo ready/valid.
El selector sólo reclama los cuatro puertos DSP, nunca 388h/389h de AdLib.

Para la ROM externa, `rom_profile=0` elige Creative y `rom_profile=1` Anchor;
sólo tiene significado cuando `rom_active==1`. `oscillator_enable` marca los
accesos síncronos requeridos por la MCU. La ROM debe presentar el dato de la
dirección muestreada en ese enable. Durante un cambio pendiente el banco sigue
siendo el del chip activo. Ambos bancos de 4 KiB son entradas privadas externas.

Se ha corregido la IRAM de la MCU en `rtl/mcu/sb_mcu_iram.sv`. Ahora es un banco
de registros con atributo Quartus ramstyle="logic", lectura síncrona de dato
anterior ante escritura simultánea, y borrado secuencial de sus 128 bytes tras
reset de máquina. La MCU permanece en reset durante ese borrado. El reset DSP
no borra RAM. Su liberación temprana durante el borrado se conserva, por lo que
la CPU empieza después y genera AA desde el firmware.

Esta decisión evita depender de la semántica read-during-write de la RAM inferida
que Quartus había advertido en Cyclone IV. Su coste son registros adicionales;
no se intenta silenciar el aviso con no_rw_check. El banco de memoria prueba
las 128 posiciones, dato anterior, escritura/lectura, enable y segundo borrado
después de llenar la memoria con datos distintos de cero.

## Pruebas reproducibles

```powershell
python tools/test_profiles.py --output build/perfiles-nuevo --creative RUTA/sbv202.hex --negative-controls
python tools/qualify_mcu.py --output build/mcu-nuevo --creative RUTA/sbv202.hex
python tools/simulate.py --output build/hdl-nuevo --negative-controls
python tools/synthesize_mcu.py --output build/area-perfiles --profiles
```

Las herramientas y JT8051 mantienen el pin y procedencia de la etapa MCU. El
generador se prepara con `tools/prepare_mcu.py`. No se incorpora firmware a las
fuentes. Los temporales de compilación .gch/.o/.a se eliminan sólo dentro del
obj_dir del ensayo terminado, conservando ejecutables, fuentes generadas y logs;
así la repetición de baterías no acumula gigabytes de cabeceras precompiladas.

La batería común ejecuta Creative, Anchor y HDL a 50 y 28,125 MHz, con reset/AA,
versión, E0, DAC directo, PCM, bloque DMA e IRQ. Cambia la solicitud con DMA e
IRQ activos, comprueba banco ROM estable, reset DSP sin cambio de chip y reset
de máquina con ack pendiente. También prueba la opción desactivada, vuelta al
HDL y otra base de E/S. Hay 452 comprobaciones por reloj, más 642 de IRAM.

Los controles negativos deben detectar un banco ROM que siga inmediatamente
la solicitud y un borrado de IRAM que sólo limpie el primer byte. Las baterías
individuales MCU y HDL se repiten con sus propios controles de IRQ, MOVX y
longitud DMA. Los resultados actuales y hashes están en profiles-validation.json.

La síntesis del selector combina ambos núcleos y su lógica de selección. No
incluye las dos ROM de programa, OPL2, mezclador, 8237, PIC, CPU principal ni
interfaz de placa. Son cifras de Analysis & Synthesis, sin fitter, Fmax, cierre
temporal ni prueba de sonido físico. Los informes anteriores se conservan como
historial de otras revisiones, no como medidas de este diseño.

Medición actual del top sb_profiles con Quartus 21.1: Cyclone V 5CSEBA6U23I7,
2855 ALMs estimados y 1551 registros; Cyclone IV E EP4CE55F23C8, 6307 LEs y
1551 registros. Ambos usan cero bits de RAM de bloques, con un bloque DSP en
Cyclone V y un multiplicador de 9 bits en Cyclone IV. Las dos ROM de 4 KiB no
se incluyen. El empaquetador comprueba que Warning 276027 no aparece en los
logs y conserva los informes completos y los hashes de las fuentes medidas.

## Continuación

La siguiente etapa ya añade pruebas de ADPCM para ambas ROM y trazas de
pausa/salida de auto-init: véanse `fidelity.md` y `fidelity-validation.json`.
La comparación independiente de software conserva las discrepancias; sigue
pendiente un oráculo de hardware para certificar muestras y tiempos.
`streams.md` amplía la continuación entre bloques y high-speed y registra
una diferencia Creative/Anchor en ADPCM de 4 bits sin nueva referencia.

La opción queda registrada y verificable para su integración posterior. El
perfil principal para comparar fidelidad sigue siendo Creative 2.02; Anchor
reproduce la opción de firmware del proyecto Snark Barker, y el HDL conserva
su etiqueta experimental. Faltan ADPCM con vectores independientes, MIDI/ADC,
captura DMA y contraste de trazas con hardware. El selector no acredita por sí
solo la fidelidad de ninguno de esos comportamientos.
