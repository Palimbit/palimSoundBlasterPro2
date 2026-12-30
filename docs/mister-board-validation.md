# MiSTer: protocolo de validación en placa

[Integración y carga](mister-integration.md) · [Auditoría de E/S](mister-io-audit.md)

**Estado: preparado, sin ejecutar.** Ninguna prueba de esta página se presenta
como resultado observado en placa. La simulación previa y el fitting son
evidencias separadas. El siguiente protocolo busca aislar fallos y conservar
un resultado repetible para ambas implementaciones de firmware.

La [entrega privada del 25 de octubre](mister-delivery-20261025.md) dejó el core,
ambos BIN y un disquete SBPROBE en la SD, con hashes comprobados por lectura
desde la MiSTer. Esa transferencia no arrancó el core ni cambia el estado de
las pruebas siguientes.

## Identidad del ensayo

Registrar revisión de DE10-Nano, FPGA, módulo SDRAM y placa de E/S; posiciones
de SW; fuente de alimentación; versión del software MiSTer; configuración de
vídeo, pantalla y ruta de audio. Comprobar pinout, tensiones y relojes frente
a la placa concreta antes de programar. No realizar una escritura persistente
de flash como parte de este protocolo.

Build candidato: `build/mister-snark-timing-r2/output_files/PCS86Snark.rbf`,
SHA-256 `311f4e3cf1500092d2ca76e073d48a4fdea981eac34a484f18ee95150cc4ddb8`.
Es privado porque contiene la BIOS del PC preexistente. No subirlo al Git.
El procedimiento de programación debe acordarse con la placa y el acceso
disponibles; esta guía no afirma que exista una placa conectada.

Registrar también SHA-256 del disco DOS de trabajo, versión de DOS, programas
de prueba y sus opciones. Usar una **copia prescindible del disco** y conservar
su original intacto. Registrar hashes del disco y de archivos de prueba antes
y después de los ciclos de reset. No usar imágenes o ejecutables sin revisar
su procedencia y estado de seguridad.

## Firmware y configuración

Preparar los BIN según [la guía de firmware](firmware.md) y
[el preparador MiSTer](mister-integration.md). Los dos archivos tienen
exactamente 4.096 bytes:

| Perfil | SHA-256 de la imagen BIN |
|---|---|
| Creative 2.02 | `ca043adee25ca2414d810fe5678d1c08522ab2035b466dc5ecad072a6d133cf2` |
| Anchor 2.01 | `b1aa3b2bcd0747dd61a68bbd626559d780ae7440dc758789351acbeccb051ad4` |

Seleccionar **220h, IRQ3, DMA1** en el programa DOS. Configurar
`SET BLASTER=A220 I3 D1` si el programa consulta esa variable. IRQ5 pertenece
al disco e IRQ7 al paralelo en esta integración. Anotar la versión devuelta
por el DSP; una diferencia entre Creative y Anchor no implica por sí sola
un fallo de bus.

Para la detección y reset está preparado [SBPROBE](dos-probe.md), con fuentes
8086 propias y controles locales contra ambos firmwares. Usar `/C` o `/A`
según el perfil cargado. Su cualificación en RTL no marca como realizadas
las pruebas DOS o físicas de esta tabla.

## Secuencia y criterios

| ID | Procedimiento | Criterio de aceptación | Estado |
|---|---|---|---|
| B01 | Reconfigurar FPGA, arrancar con `None` y después con `AdLib`, sin cargar DSP. | PC arranca; PC Speaker funciona; AdLib produce FM cuando se selecciona. | Pendiente |
| B02 | Seleccionar Snark Barker sin banco válido. | El PC sigue operativo; el MCU no responde como firmware arrancado. | Pendiente |
| B03 | Cargar Creative mediante F1 desde la SD del HPS. Seleccionar su perfil y aplicar reset global. | La transferencia termina, el PC sale de reset y se detecta el DSP 2.02 en 220h. | Pendiente |
| B04 | Cargar Anchor mediante F2, seleccionar su perfil y aplicar reset global. Volver al perfil Creative. | Ambos bancos arrancan; cargar uno conserva el otro; la selección cambia con reset global. | Pendiente |
| B05 | En una copia de ensayo, cargar un BIN corto y otro con CRC incorrecto; volver a cargar uno válido. | El banco incorrecto queda inválido; el otro banco permanece utilizable; la recuperación no requiere cambiar de RBF. | Pendiente |
| B06 | Reproducir PCM por DMA1 con un diagnóstico identificado, primero un bloque y después varios tamaños y tasas. Repetir con cada firmware. | Contenido, duración y final de bloque correctos; IRQ3 reconocida; no bloqueos ni repetición accidental del último bloque. | Pendiente |
| B07 | Repetir PCM y FM simultáneos, incluida la ventana OPL de 388h/389h y su alias 228h/229h. | Ambos accesos controlan el OPL compartido; PCM y FM coexisten sin bloqueos. | Pendiente |
| B08 | Probar sonido con CMS instalado y desinstalado, aplicando reset global en cada cambio. | Sólo la opción instalada produce CMS; comparar con los límites de arranque documentados. | Pendiente |
| B09 | Mantener un tono de PC Speaker y silenciar la tarjeta; hacer la prueba inversa. Repetir con `None`. | Cada volumen afecta sólo a su fuente; Speaker sigue disponible con `None`. | Pendiente |
| B10 | Repetir reset del puerto DSP durante PCM, luego reset global y recarga de firmware en una máquina inactiva. | Se recupera el dispositivo; no confundir reset DSP, reset global y reconfiguración FPGA. | Pendiente |
| B11 | Leer el mismo archivo del disco de trabajo antes y después de al menos 20 resets globales y cambios de banco. | Hash del archivo idéntico; sin errores de disco ni bloqueo de IRQ5. Registrar cualquier escritura DOS esperada por separado. | Pendiente |
| B12 | Capturar DMA de entrada con ambos firmwares. | El backend actual entrega su nivel digital constante; no se interpreta como captura de micrófono físico. | Pendiente |
| B13 | Ejecutar una sesión de 30 minutos con PCM, FM y lecturas de disco; registrar temperatura y condiciones. | Sin cuelgues, pérdidas sostenidas, reinicios ni errores nuevos de disco. | Pendiente |
| B14 | Repetir audio por las salidas existentes de MiSTer y cambiar el modo de vídeo durante PCM. | En cada modo estable, audio correcto; tras el reescaneo HDMI, el enlace se recupera y el PC/DSP continúa sin reinicio. Registrar la configuración por ruta. | Pendiente |

Repetir B06, B07 y B10 con Creative y Anchor. Registrar muestras, tasa, tamaño
de bloque, número de repeticiones y resultado por perfil. La comparación de
fidelidad requiere estímulos y capturas equivalentes; no basta con que ambos
perfiles emitan sonido. No se exige que dos firmwares distintos produzcan
salidas idénticas para comandos cuyo comportamiento difiere documentadamente.

En B14 distinguir la pausa del receptor HDMI durante su resincronización de
un reinicio o una pérdida de muestras en la tarjeta. Una salida independiente
del enlace permite observar esa diferencia. Esta prueba comprueba la
integración del periférico con el backend existente; la auditoría eléctrica
general de HDMI corresponde a una tarea de plataforma separada.

## Registro del resultado

Crear un recibo local con identidad del hardware, hashes de entradas, ID de
cada ensayo, hora, observación, fallo y enlaces a las capturas. Cada fila puede
ser `pass`, `fail` o `not-run`; no convertir una omisión en aprobado. Conservar
la primera incidencia antes de repetir la prueba y anotar el motivo de la
repetición.

Las capturas crudas y los discos permanecen fuera de Git. Un resumen público
puede incluir hashes, configuración, medidas y límites comprobados. Actualizar
el estado consolidado sólo después de contar con ese recibo.

La captura física, MIDI y gameport externos siguen sin backend conectado.
No forman parte de una declaración de tarjeta completa en placa. El destino
EP4CE55/DeMiSTify necesita su propia composición, fitting y protocolo físico.
