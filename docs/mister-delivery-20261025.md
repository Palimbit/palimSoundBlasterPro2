# MiSTer: entrega privada del core de sonido

[Integración](mister-integration.md) · [Protocolo de placa](mister-board-validation.md) ·
[Recibo sin binarios](mister-delivery-20261025.json)

El 25 de octubre de 2026 se copiaron por FTP binario seis archivos nuevos a la
MiSTer del propietario. Cada archivo se verificó por SHA-256 leyendo desde la
placa tanto la copia temporal como el nombre final. El RBF estable VideoFIFO
conservó su hash antes y después. **La entrega no arrancó el core ni ejecutó
pruebas en placa.** Los binarios permanecen fuera de Git y de las publicaciones.

## Archivos y primera prueba

- Core: `/media/fat/_Computer/OlivettiPCS86_Snark_20261025.rbf`.
- Firmware y diagnóstico: `/media/fat/games/PCS86RW/Snark_20261025/`.
- Esa carpeta contiene `creative202.bin`, `anchor201.bin`, `SBPROBE.COM`,
  `SBPROBE_20261025.img` y `LEEME.txt`.

Seleccionar el core desde el menú MiSTer. Mantener `Disk writes=Protected` y
arrancar DOS desde una copia de trabajo conocida. El paquete no incluye DOS.

1. Usar `Load Creative DSP (4 KB)` para cargar `creative202.bin`.
2. Elegir `Card=Snark Barker`, `DSP firmware=Creative 2.02` y `Reset PCS 86`.
3. Montar `SBPROBE_20261025.img` en `Floppy B (720 KB)` y, con el audio detenido,
   ejecutar `B:\SBPROBE /C`. Se espera versión `02.02` y `PASS`.
4. Cargar `anchor201.bin` mediante `Load Anchor DSP (4 KB)`, seleccionar
   `Anchor 2.01`, aplicar reset global y ejecutar `B:\SBPROBE /A`.
   Se espera versión `02.01` y `PASS`.

El disquete es FAT12 de datos de 720 KiB, sin sistema operativo. Sus dos archivos
se extrajeron localmente con 7-Zip 19.00 y coincidieron byte a byte con el COM
cualificado y las instrucciones. SBPROBE comprueba reset, versión y eco; las
pruebas de DMA1, IRQ3 y audio siguen pendientes. Para programas de sonido usar
`A220 I3 D1`. Los volúmenes de tarjeta y PC Speaker son independientes.

## BIOS del PC y firmware del DSP

El propietario recordó correctamente el cargador externo `rom_sdram_loader`
del core donante. Ese componente recibe un archivo de 64 KiB, escribe en SDRAM,
verifica el contenido por lectura y CRC, y sólo entonces permite liberar la CPU.
La fuente está en `rtl/storage/rom_sdram_loader.v` del checkout donante
de OlivettiPCS86 (core MiSTer), HEAD `a2d63f8764cbe7abd58287506c8c32894022ec4c`;
el contexto y sus límites están en
`docs/worklog/2026-10-22-cache-integration.md` de ese checkout.

La variante de sonido parte del snapshot estable VideoFIFO anterior y usa
`pcs86_bios_bram_loader.v`: su `$readmemh("BIOS16.hex", rom)` incorpora la BIOS
al RBF y posteriormente la copia y verifica durante el arranque. La expresión
«runtime-loaded» en la memoria receptora no acredita una carga desde SD.
En este RBF no hay selector OSD para la BIOS del PC.

Los **dos firmwares DSP sí se cargan externamente** desde la SD mediante los
selectores del OSD. El RBF entregado conserva la BIOS privada del PC, por lo
que es una entrega privada de ensayo. Para preparar una distribución pública
queda reutilizar y conectar el cargador de BIOS existente a MiSTer, verificar
ausencia de BIOS incorporada y probar arranque, carga errónea y resets. Esa
integración no se realizó como parte de esta transferencia.

## Evidencia y límites

Se repitió la auditoría de identidad antes de empaquetar: 407 archivos de la
base, 399 fuentes compiladas y RBF coinciden con sus recibos. No se modificó
RTL, pinout ni temporización; no se repitió fitting. Se entregó el RBF
`311f4e3cf1500092d2ca76e073d48a4fdea981eac34a484f18ee95150cc4ddb8`,
sin incorporar el experimento HDMI de la rama separada.

El recibo privado completo permanece en
`build/mister-delivery-20261025/ftp-receipt.json`, SHA-256
`08a7fc92698d7a38902526eaf344b6df952d2c2a6d0972d0cf91f1251ee63cf6`.
El recibo público sólo contiene rutas, tamaños, hashes y resultados de entrega.
El [protocolo físico](mister-board-validation.md) conserva sus pruebas pendientes.
