# MiSTer: cobertura de E/S y preparación de la prueba de placa

[Integración](mister-integration.md) · [Estado](project-status.md) ·
[Inventario verificable](mister-io-audit.json) · [Pruebas de placa](mister-board-validation.md)

Revisión del 24 de octubre de 2026 sobre el build económico cualificado del
commit `90487b6710374e3df0c206d3423a78b009c64ac0`. Es una **observación de las
fuentes y los informes locales**. No constituye medida eléctrica ni cierre
de temporización de las interfaces externas.

## Resultado

Las **4 entradas y 50 salidas** pendientes coinciden, por nombre y comentario
de TimeQuest, con las del snapshot `mister-video-fifo-20261022-r1` anterior a
la integración de Snark Barker. Se han verificado los hashes de las 407
entradas de aquella base y de las 399 fuentes del build integrado, además de
los dos RBF. Esta coincidencia demuestra que la lista pendiente es heredada;
no demuestra que sus rutas físicas, cargas o márgenes sean iguales.

El inventario contiene cada dirección de cada puerto y su asignación física
`PIN_*` extraída del QSF. Un pin bidireccional puede aparecer dos veces.
Los dos paneles de TimeQuest deben coincidir; la herramienta rechaza una
entrada desconocida, un pin sin asignación o un informe incompleto.

| Grupo | Entradas | Salidas | Observación y acción pendiente |
|---|---:|---:|---|
| Vídeo HDMI | 0 | 28 | Reloj reenviado con DDIO, 24 datos, DE, HS y VS. Definir las relaciones externas de reloj y retardos del receptor para los modos de vídeo admitidos. |
| Audio HDMI | 0 | 4 | MCLK, SCLK, LRCLK e I2S. Revisar receptor y retardos externos; el paso de las rutas internas no cubre el enlace físico. |
| Control HDMI/HPS | 2 | 2 | SDA bidireccional, SCL e interrupción. Revisar las fronteras de las primitivas HPS de I2C y GPIO. |
| Expansor de E/S | 1 | 2 | `IO_SDA`/`IO_SCL` conectados a MCP23009, controlador local nominal de 500 kHz. Revisar las capturas de SDA y su presupuesto externo. |
| Indicadores | 0 | 3 | `LED[0]`, `[2]` y `[6]`: indicadores de estado, candidatos a una excepción de salida documentada. |
| Detección SD / SPDIF | 1 | 1 | `SDCD_SPDIF` comparte detección de tarjeta y salida de audio según el modo de plataforma. No clasificar todo el pin como entrada lenta. |
| SD secundaria / vídeo | 0 | 6 | Los pines SDIO pueden llevar vídeo. El SPI secundario del core está desactivado, pero el multiplexor de plataforma sigue presente. |
| Selección SD compartida | 0 | 1 | `SD_SPI_CS` conserva selección de modo y salida condicional; revisar su función efectiva por configuración. |
| Expansión / I2S | 0 | 3 | `USER_IO[2]`, `[4]`, `[5]`: bus del core liberado, con I2S opcional si `SW[1]` lo selecciona. |
| **Total** | **4** | **50** | Sin nuevas excepciones de temporización. |

## La SD del cargador

En `pcs86_post.sv`, `SD_SCK`, `SD_MOSI` y `SD_CS` están en alta impedancia.
El core también libera `USER_OUT`. Esas asignaciones se comprueban al repetir
la auditoría; si cambian, debe revisarse la clasificación.

El cargador DSP usa **el sistema de archivos del HPS y el canal `ioctl`**.
Los pines SDIO de la tabla pertenecen al puerto secundario y sus funciones
compartidas. Su presencia en el informe no significa que falte implementar
un controlador SPI para leer los BIN del DSP. La lectura física desde la SD
del HPS sigue pendiente de prueba en placa.

## Qué falta para cerrar las E/S

La prioridad es HDMI de vídeo y audio. Se necesita identificar la revisión
de DE10-Nano, receptor y configuración de captura, presupuestar los retardos
de placa y documentar las relaciones entre los relojes reenviados y los datos.
El selector de reloj HDMI admite más de un origen; una restricción que sólo
cubra el modo escalado no acredita el modo directo.

Después se revisarán I2C, la interrupción hacia HPS, detección de tarjeta y
los modos compartidos de expansión. `sys/i2c.v` consulta SDA directamente en
su secuenciador: su baja frecuencia por sí sola no acredita sincronización
ni autoriza a excluir todas sus capturas del análisis.

La salida de un LED puede justificarse como indicador sin reloj receptor.
Esa justificación no se traslada a HDMI, I2S ni a un conector con varios usos.
No se han añadido retardos arbitrarios ni excepciones generales para reducir
el contador de puertos pendientes.

Esta revisión tampoco cubre todas las excepciones ya existentes en el SDC
de plataforma: los puertos que el informe no enumera pueden tener una
excepción previa y no necesariamente un presupuesto externo comprobado.

## Repetición

Desde el repositorio y con los artefactos locales del build identificado:

```powershell
python -X utf8 tools/audit_mister_io.py --stage build/mister-snark-timing-r2 --output build/mister-io-audit-local.json --negative-controls
```

La herramienta no invoca Quartus, no modifica restricciones y no programa
placas. Comprueba fuentes, informes y bitstreams contra el recibo temporal
anterior. El inventario versionado sólo contiene metadatos y hashes.
Los tres controles negativos fueron rechazados. No se repitieron las pruebas
HDL ni el fitting porque esta sesión no modifica fuentes de hardware ni SDC.

El margen interno mínimo de setup sigue siendo **+0,059 ns en HDMI** y el
de sonido **+2,975 ns** en el build ya cualificado. Un presupuesto externo nuevo
puede descubrir rutas que necesiten corrección; estos valores no anticipan
el resultado de ese análisis.
