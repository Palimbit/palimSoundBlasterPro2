# Cargador y memoria del firmware DSP

[Inicio](../README.md) · [Documentación](README.md) · [Obtener las ROM](firmware.md) · [Estado](project-status.md)

`rtl/mcu/sb_firmware_store.sv` implementa el extremo del periférico que recibe
una imagen de firmware y la conserva en RAM de la FPGA. Usa un único `clk`,
sin inicialización desde HEX/MIF ni bytes de firmware en el RTL o bitstream.
El lector SD, el menú y la transferencia desde MiSTer o DeMiSTify siguen
siendo responsabilidad del core anfitrión; esos adaptadores no están integrados.
La conexión del almacén al MCU y al audio ya existe en
[`sb_card_production`](production.md).

Los destinos activos son **MiSTer y EP4CE55 con DeMiSTify**. La selección de
placa no impone una variante de audio ni exige mantener el antiguo presupuesto
de SiDi. La revisión concreta de la placa EP4CE55 sigue pendiente.

## Memoria y perfiles

- `BANKS=1`: 4 KiB físicos, disponibles para el último perfil cargado. Cargar
  Anchor invalida la copia Creative anterior y viceversa, incluso si la carga falla.
- `BANKS=2`: 8 KiB físicos, un banco por perfil. Una carga fallida invalida
  su banco; conserva el otro banco completo.
- `requested_bank=0` identifica Creative; `1`, Anchor. `active_bank` se
  actualiza solamente mientras `cold_reset` está activo. Fuera de ese reset,
  `profile_pending` avisa de una petición aún no aplicada.

El módulo distingue **dos resets**. `reset_n` es la inicialización del
cargador: invalida todos los bancos, sin borrar físicamente la RAM.
`cold_reset` es el reset global de la máquina: permite cargar y cambiar de
perfil, pero conserva los bancos que ya eran válidos. El reset del puerto
DSP no se conecta a ninguno de ellos; debe conservar ROM, perfil e IRAM.

## Protocolo de carga

Todas las señales son síncronas a `clk`. El adaptador del anfitrión resuelve
cualquier cruce de dominio antes de llegar aquí. Cada `load_write` alto en
un flanco representa **un byte**; no hay espera interna ni FIFO.

1. Mantener `cold_reset=1`. Preparar `load_bank` y el CRC32 esperado; pulsar
   `load_start` durante un ciclo. El módulo captura banco/CRC, invalida el
   destino y activa `busy`.
2. Enviar exactamente **4.096 bytes**, con `load_addr=0..4095` en orden,
   `load_data[7:0]` y `load_write=1`. Se admiten pausas con `load_write=0`.
   No cambiar de transacción mediante otro pulso de inicio.
3. Después del último byte, pulsar `load_finish` en otro ciclo, sin escritura.
   Solo se activa `bank_valid[load_bank]` si longitud y CRC coinciden.
4. Comprobar `!busy`, `!load_error` y el banco válido antes de liberar el
   reset global. El MCU debe usar `reset_n = !mcu_reset` del cargador.

Se rechazan direcciones repetidas, saltos, valores fuera de rango, bytes
sobrantes, finalización anticipada, controles contradictorios y CRC erróneo.
`load_abort` o liberar el reset global antes de terminar cancela la carga.
Un nuevo inicio aceptado limpia `load_error`. Los intentos de cargar durante
ejecución se rechazan sin alterar la imagen válida que se está ejecutando.

`mcu_reset` permanece activo durante inicialización, reset global, carga o
ausencia de la imagen seleccionada. El cargador no genera el reset global
del XT: el anfitrión debe coordinarlo con DMA/PIC y transferencias pendientes.

## Formato y comprobación

La entrada es el **binario decodificado de 4 KiB**, rellenando direcciones
no pobladas con `FF`, no el texto Intel HEX. La [guía de firmware](firmware.md)
documenta commits, hashes de archivos y SHA-256 de esas imágenes canónicas.

El CRC es CRC32 IEEE reflejado, polinomio `EDB88320`, estado inicial y XOR
final `FFFFFFFF`: coincide con `zlib.crc32(imagen)`. Su función es detectar
errores de transferencia; **no autentica el firmware ni comprueba su SHA-256**.
El anfitrión debe comprobar identidad y perfil usando el manifiesto antes
de proporcionar la imagen y el CRC esperado. El módulo no decide derechos
de uso ni convierte una imagen diferente en el perfil solicitado.
Para las imágenes canónicas identificadas, el CRC esperado es `001AD348`
para Creative y `82CA456B` para Anchor. Ambos figuran, junto a sus SHA-256,
en el informe de validación.

## Interfaz con el MCU

`rom_enable` recibe `oscillator_enable` del JT8051. `rom_addr[11:0]` selecciona
el byte; `rom_data` es una lectura síncrona que conserva su resultado sin
enable. Durante reset o sin banco válido, la salida pública es `FF`.
La ventana de 4 KiB y cualquier alias sobre las direcciones altas del MCU
se definen en el wrapper: el banco de pruebas conserva la ventana repetida
utilizada por los ensayos previos, sin declarar un mapa físico nuevo.

Las pruebas componen el cargador con `sb_card_mcu`, sin el prototipo por
comandos. Esta composición de banco no sustituye el top final de tarjeta,
su encaminamiento OPL/CMS, ni el adaptador de plataforma.

## Implementación Intel

Para síntesis en ambos destinos se selecciona **`INTEL_RAM=1`** y el
`DEVICE_FAMILY` correspondiente: `Cyclone V` o `Cyclone IV E`. Se instancia
`altsyncram` en modo `SINGLE_PORT`, con un único reloj/enable y sin archivo
de inicialización. Carga y ejecución son excluyentes, así que comparten
puerto y dirección. Durante escrituras el dato leído queda enmascarado por
el reset; no se depende de él.

La rama `INTEL_RAM=0` es el modelo comportamental portátil usado como
referencia de simulación. **No es la rama cualificada para síntesis Intel**:
las primeras inferencias automáticas dieron el aviso 276027 en Cyclone IV.
Se rechazaron esos mapas y se sustituyeron por la instancia explícita.
No se usa `no_rw_check` ni se oculta el aviso.

La instancia Intel se contrasta con Icarus, en cuatro estados, y el modelo
`altera_mf.v` de Quartus Lite 21.1, leído de la instalación local. Ese modelo
mantiene sus términos y su hash; no se copia a nuestro Git ni a las entregas.
No se declara simulación de una netlist ajustada ni prueba física.

## Pruebas y estimación

La batería pública usa dos imágenes sintéticas de 4 KiB y CRC calculado
independientemente en Python. Incluye lectura de todos los bytes, pausas,
cambios de perfil, cargas fallidas y tres mutantes que deben rechazarse:
bypass de CRC, cambio de banco en vivo y aceptación de una imagen truncada
cuyo CRC de prefijo sí es correcto.

La batería MCU privada carga ambas ROM por el puerto de escritura y prueba
reset/`AA`, versión, eco, DAC y retención de IRAM ante reset DSP a 50 y
28,125 MHz, con uno/dos bancos. Sus HEX/MEM permanecen bajo directorios
ignorados; el informe solo conserva hashes y resultados.

| Memoria | MiSTer, 5CSEBA6U23I7 | EP4CE55F23C8 | Bits de RAM |
|---|---:|---:|---:|
| 4 KiB, un banco | 87 ALM estimadas | 182 LE | 32.768 |
| 8 KiB, dos bancos | 86 ALM estimadas | 185 LE | 65.536 |

Ambos modos usan 83 registros y ningún DSP/multiplicador en estos mapas.
La diferencia de una ALM no implica una ventaja general del modo mayor:
son estimaciones de Analysis & Synthesis. Se excluyen MCU, tarjeta, XT y
backend; no hay fitting, cierre temporal ni promesa de encaje completo.
Los bits de RAM son capacidad lógica utilizada, sin afirmar que coincidan
con toda la capacidad física reservada en bloques M9K/M10K.
El resumen con hashes está en [firmware-store-validation.json](firmware-store-validation.json).

Reproducción pública, con directorios de salida nuevos:

```powershell
python -X utf8 tools/qualify_firmware_store.py --output build/firmware-store --negative-controls
python -X utf8 tools/qualify_firmware_ram.py --output build/firmware-ram-intel
python -X utf8 tools/synthesize_firmware_store.py --output build/firmware-store-area
```

El primer comando usa Verilator; el segundo requiere Icarus y la biblioteca
Intel local, con rutas sustituibles por `--iverilog`, `--vvp` y `--library`.
El tercero usa Quartus y selecciona explícitamente la rama de memoria Intel.
La regresión general sigue siendo `tools/simulate.py --negative-controls`.

Con las dependencias JT8051 y las ROM privadas ya preparadas:

```powershell
python -X utf8 tools/qualify_loaded_firmware.py --output build/loaded-firmware --creative work/firmware-compare/sbv202.hex
python -X utf8 tools/qualify_loaded_firmware.py --output build/loaded-intel-cv --creative work/firmware-compare/sbv202.hex --intel-ram
python -X utf8 tools/qualify_loaded_firmware.py --output build/loaded-intel-civ --creative work/firmware-compare/sbv202.hex --intel-ram --device-family 'Cyclone IV E'
```

El cargador y su banco sintético son MIT. El banco que compone JT8051 y la
MCU es GPL-3.0-or-later, como las composiciones existentes. Los términos de
Intel y del firmware son independientes de esas licencias.
