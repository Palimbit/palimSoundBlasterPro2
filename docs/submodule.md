# Consumir SoundBlaster como submódulo

[Inicio](../README.md) · [Periférico](production.md) · [Audio compacto](compact-pcm.md) ·
[Licencias](licensing.md)

Repositorio de destino: **https://github.com/Palimbit/SoundBlaster**.
Fijar siempre el commit validado en el repositorio anfitrión. No seguir una
rama flotante durante las compilaciones reproducibles.

```sh
git submodule add https://github.com/Palimbit/SoundBlaster.git rtl/SoundBlaster
git -C rtl/SoundBlaster checkout <commit-validado>
git add .gitmodules rtl/SoundBlaster
```

El commit concreto se entrega después de pasar las comprobaciones. Esta guía
no modifica el core estable ni añade por sí sola un gitlink a PCS86.

## Frontera genérica

`sb_card_production` es el periférico: un JT8051, bancos cargables, bus lógico,
DMA e IRQ y una ruta de audio. El anfitrión conserva CPU, memoria de máquina,
PIC/8237, OPL2, PC Speaker, almacenamiento, menú y transporte de audio.

El [manifiesto de fuentes](../config/hdl-sources.json) separa `generic` y
`mister_pcs86_additions`. El perfil `card` no incluye módulos `rtl/mister`,
constraints de placa, OPL2 ni CMS. El anfitrión conecta los motores de sonido
externos por los puertos del periférico. No hay BIOS ni firmware DSP en el
repositorio, en el exportador ni en sus entradas obligatorias.

Para salida digital compacta seleccionar `COMPACT_PCM=1`. El genérico conserva
`COMPACT_PCM=0` por compatibilidad con el modelo anterior. `ECONOMY` selecciona
el modelo de red analógica cuando `COMPACT_PCM=0`; no cambia la ruta compacta.
La salida compacta requiere `CLOCK_HZ=50000000`; ofrece PCM16 estéreo con pulso
válido a 48/96 kHz. La composición completa se ha probado aquí a 48 kHz.

`volume_setting=0/1/2/3` significa silencio/cuarto/mitad/máximo para PCM
compacto. Aplicar ese volumen antes de saturar y no repetirlo después. El
volumen del PC Speaker pertenece al anfitrión y es independiente.

## Dependencias abiertas, obtenidas por separado

JT8051 se fija en
`f64dbe2fd4a93df954d74248bf65b4abe8d97a57`, GPL-3.0-or-later, sin modificar.
Sus fuentes y hashes están en
[el manifiesto de dependencia](../config/jt8051-dependency.json).
Para la preparación habitual desde la raíz de este submódulo:

```sh
git clone --filter=blob:none --no-checkout https://github.com/jotego/jtcores reference/jtcores
git -C reference/jtcores checkout f64dbe2fd4a93df954d74248bf65b4abe8d97a57
python tools/prepare_mcu.py --output build/mcu-deps
```

La generación necesita Go; se puede indicar su ejecutable con `--go`. El
microcódigo abierto `jt8051.uc` y sus cabeceras se generan localmente y no son
el firmware propietario del DSP. No se versionan. El exportador comprueba sus
hashes y los de las fuentes fijadas antes de generar el listado.

Desde el proyecto anfitrión, con rutas adaptadas a sus dependencias:

```sh
python rtl/SoundBlaster/tools/export_sources.py --profile card --jtcores rtl/SoundBlaster/reference/jtcores --microcode rtl/SoundBlaster/build/mcu-deps --output build/soundblaster
```

Se generan `soundblaster.qip`, `sources.json` y las tres salidas del generador
JT8051. Añadir el QIP al proyecto Quartus. Mantener ese directorio generado
como directorio de trabajo/acceso del microcódigo durante síntesis y simulación;
los includes ya están en el QIP. Para otros flujos, `sources.json` contiene
fuentes e includes ordenados. `INTEL_RAM=1` requiere primitivas Intel; con
`INTEL_RAM=0` se utiliza la memoria portable. No ejecutar el exportador dentro
del árbol versionado: genera rutas de la máquina local y exige carpeta nueva.

## Integración MiSTer/PCS86 separada

El perfil `mister-pcs86` añade el adaptador HPS, cruces de reloj, par CMS
opcional y mezcla con PC Speaker. Requiere además la dependencia SAA1099
identificada en [CMS](cms-dependency.json), obtenida por separado con su aviso
GPL-2.0-or-later y `LICENSE`. Pasar `--saa1099 <directorio>` al exportador.
No copia un segundo OPL2: el core aporta `cpu_pcs86_adlib_byte`, su único motor
OPL y `pcs86_audio_mix` con sus licencias originales.

El adaptador selecciona `COMPACT_PCM=1` por defecto. Su entrada OSD
`card_volume=0/1/2/3` significa máximo/mitad/cuarto/silencio y se sincroniza
con dos registros antes de convertirla al orden del periférico. No atenuar
otra vez el PCM que llega al mezclador.

El QIP de ese perfil incluye `synth/mister_snark.sdc`, específico de las
jerarquías MiSTer/PCS86 documentadas (`sound`, `system`). No aplicar esas
excepciones al perfil genérico ni trasladarlas a otra FPGA sin revisión.
La excepción del volumen termina sólo en `volume_meta`; el segundo registro
y la conversión PCM siguen temporizados. El anfitrión conserva las constraints
de placa, relojes, resets y señales externas.

Los preparadores históricos de un core PCS86 completo dependen de su snapshot
privado y no son el punto de entrada del submódulo. El cargador de BIOS del PC
pertenece al core anfitrión. Sus BIOS y los firmwares DSP se obtienen/cargan
externamente; [la guía de firmware](firmware.md) conserva commits y hashes.

## Validación y límites

El [recibo de preparación](submodule-validation.json) identifica fuentes,
pruebas, controles negativos, síntesis y comprobación de contenido Git.
La evidencia previa de MiSTer se conserva separada de las pruebas nuevas.
Consumir el mismo commit no acredita automáticamente fitting, CDC o pruebas
físicas de otro core o de EP55. El [protocolo](mister-board-validation.md)
permite registrar los ensayos pendientes sin convertir la escucha comunicada
por el propietario en una medición calibrada de fidelidad.
